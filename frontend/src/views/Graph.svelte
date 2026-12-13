<script lang="ts">
  import { untrack } from "svelte";
  import cytoscape from "cytoscape";
  import dagre from "cytoscape-dagre";
  import type { Brief } from "../lib/api";
  import { app, go } from "../lib/state.svelte";
  import { loadTree, treeStore } from "../lib/tree.svelte";
  import { ink } from "../lib/ink.svelte";

  cytoscape.use(dagre);

  let { id }: { id?: string } = $props();

  let container = $state<HTMLDivElement | null>(null);
  let showLinks = $state(localStorage.getItem("graph-links") !== "off");
  let hovered = $state<Brief | null>(null);
  let themeTick = $state(0);
  let error = $state<string | null>(null);
  let fontsReady = $state(false);
  let cy: cytoscape.Core | null = null;
  // zoom and pan to restore when the graph is redrawn for the same scope
  let kept: { scope: string; zoom: number; pan: cytoscape.Position } | null = null;

  // label sizes are measured once, so wait for the web fonts
  document.fonts.ready.then(() => (fontsReady = true));

  $effect(() => localStorage.setItem("graph-links", showLinks ? "on" : "off"));

  $effect(() => {
    void app.tick;
    loadTree().catch((e) => (error = e.message));
  });

  // rebuild colours when the theme changes
  $effect(() => {
    const mo = new MutationObserver(() => themeTick++);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = matchMedia("(prefers-color-scheme: dark)");
    const onMq = () => themeTick++;
    mq.addEventListener("change", onMq);
    return () => {
      mo.disconnect();
      mq.removeEventListener("change", onMq);
    };
  });

  const tree = $derived(treeStore.tree);
  const focus = $derived(id && tree?.nodes[id] ? id : undefined);

  // The inks depend only on the two sets of initials. app.meta itself is
  // replaced by every background check for changes (every 10 s and on
  // focus), so the drawing effect must not read it, or it redraws the graph
  // and throws away the zoom.
  const inkPair = $derived(app.meta ? [app.meta.me, app.meta.them].sort().join(" ") : "");

  const scope = $derived.by((): Set<string> | null => {
    const t = tree;
    if (!t) return null;
    if (!focus) return new Set(Object.keys(t.nodes));
    const s = new Set<string>();
    const stack = [focus];
    while (stack.length) {
      const u = stack.pop()!;
      if (s.has(u)) continue;
      s.add(u);
      stack.push(...t.nodes[u].children);
    }
    let cur = t.nodes[focus].dominant_parent;
    while (cur && !s.has(cur)) {
      s.add(cur);
      cur = t.nodes[cur].dominant_parent;
    }
    return s;
  });

  function cssVar(name: string): string {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  function shorten(s: string, n = 60): string {
    return s.length > n ? s.slice(0, n - 1) + "…" : s;
  }

  $effect(() => {
    const t = tree;
    const ids = scope;
    const el = container;
    const scopeKey = focus ?? "";
    void themeTick;
    void inkPair;
    if (!t || !ids || !el || !fontsReady) return;
    const inkOf = (author: string | null | undefined) => untrack(() => ink(author));
    // showing or hiding typed links is the effect below, not a redraw
    const linksOn = untrack(() => showLinks);

    const colours = {
      a: cssVar("--ink-a"),
      b: cssVar("--ink-b"),
      none: cssVar("--faint"),
      text: cssVar("--text"),
      surface: cssVar("--surface"),
      rule: cssVar("--rule-strong"),
      hl: cssVar("--hl-solid"),
      muted: cssVar("--muted"),
      lt: {
        duplicates: cssVar("--lt-duplicates"),
        see_also: cssVar("--lt-see_also"),
        contradicts: cssVar("--lt-contradicts"),
        answers: cssVar("--lt-answers"),
        generalises: cssVar("--lt-generalises"),
        resolves: cssVar("--text"),
      } as Record<string, string>,
    };

    const elements: cytoscape.ElementDefinition[] = [];
    for (const nid of ids) {
      const n = t.nodes[nid];
      const inkName = inkOf(n.author);
      elements.push({
        data: { id: nid, label: shorten(n.title), ink: inkName === "ink-a" ? colours.a : inkName === "ink-b" ? colours.b : colours.none },
        classes: [
          n.eff_status === "parked" || n.eff_status === "resolved" ? "quiet" : "",
          n.unread ? "unread" : "",
          n.open_leaf ? "leaf" : "",
          nid === focus ? "focus" : "",
          n.problem === "error" ? "broken" : "",
        ].join(" "),
      });
    }
    t.edges.forEach((e, i) => {
      if (!ids.has(e.source) || !ids.has(e.target)) return;
      if (e.type === "parent") {
        elements.push({ data: { id: `p${i}`, source: e.source, target: e.target }, classes: "parent" });
      } else {
        elements.push({ data: { id: `l${i}`, source: e.source, target: e.target, colour: colours.lt[e.type] ?? colours.muted, type: e.type }, classes: linksOn ? "typed" : "typed hidden" });
      }
    });

    // a redraw for the same scope (files changed on disk, theme switched) keeps the view
    const restore = kept?.scope === scopeKey ? kept : null;
    kept = null;

    cy = cytoscape({
      container: el,
      elements,
      minZoom: 0.15,
      maxZoom: 2.5,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: "node",
          style: {
            shape: "round-rectangle",
            "background-color": colours.surface,
            "border-width": 2,
            "border-color": "data(ink)",
            label: "data(label)",
            color: colours.text,
            "font-family": "Literata Variable, Georgia, serif",
            "font-size": 12,
            "text-wrap": "wrap",
            "text-max-width": "150px",
            "text-valign": "center",
            "text-halign": "center",
            width: 170,
            height: "label",
            padding: "8px",
          },
        },
        { selector: "node.leaf", style: { "border-width": 3, "border-style": "double" } },
        { selector: "node.unread", style: { "underlay-color": colours.hl, "underlay-opacity": 0.9, "underlay-padding": 5, "underlay-shape": "round-rectangle" } },
        { selector: "node.quiet", style: { opacity: 0.35 } },
        { selector: "node.focus", style: { "border-width": 4, "font-weight": 700 } },
        { selector: "node.broken", style: { "border-style": "dashed" } },
        { selector: "node:active, node:selected", style: { "overlay-opacity": 0.08 } },
        { selector: "edge.parent", style: { width: 1.5, "line-color": colours.rule, "curve-style": "bezier", "target-arrow-shape": "none" } },
        {
          selector: "edge.typed",
          style: {
            width: 1.6,
            "line-style": "dashed",
            "line-dash-pattern": [6, 4],
            "line-color": "data(colour)",
            "target-arrow-color": "data(colour)",
            "target-arrow-shape": "triangle",
            "arrow-scale": 0.9,
            "curve-style": "unbundled-bezier",
            "control-point-distances": [40],
            "control-point-weights": [0.5],
          },
        },
        { selector: "edge.typed.hidden", style: { display: "none" } },
      ],
    });

    cy.elements()
      .not(".typed")
      .layout({ name: "dagre", rankDir: "TB", nodeSep: 18, rankSep: 46, edgeSep: 8, fit: !restore, padding: 30 } as cytoscape.LayoutOptions)
      .run();
    if (restore) cy.viewport({ zoom: restore.zoom, pan: restore.pan });
    else cy.fit(undefined, 30);

    cy.on("tap", "node", (ev) => go(`/node/${ev.target.id()}`));
    (window as unknown as { __cy?: cytoscape.Core }).__cy = cy; // for the browser tests
    cy.on("mouseover", "node", (ev) => {
      hovered = t.nodes[ev.target.id()] ?? null;
      el.style.cursor = "pointer";
    });
    cy.on("mouseout", "node", () => {
      hovered = null;
      el.style.cursor = "";
    });

    return () => {
      if (cy) kept = { scope: scopeKey, zoom: cy.zoom(), pan: { ...cy.pan() } };
      cy?.destroy();
      cy = null;
    };
  });

  $effect(() => {
    const hide = !showLinks;
    untrack(() => cy?.edges(".typed").toggleClass("hidden", hide));
  });

  function fit() {
    cy?.fit(undefined, 30);
  }
</script>

<div class="graph-page">
  <div class="toolbar">
    <p class="eyebrow">Graph</p>
    <div class="scope">
      <a href="#/graph" class:on={!focus}>Whole conversation</a>
      {#if focus && tree}
        <span class="on">Branch from <a href="#/node/{focus}">{tree.nodes[focus].title}</a></span>
      {/if}
    </div>
    <label class="toggle"><input type="checkbox" bind:checked={showLinks} /> Typed links</label>
    <button class="btn quiet" onclick={fit}>Fit to screen</button>
  </div>

  <div class="legend" aria-label="Legend">
    {#if app.meta}
      {#each [app.meta.me, app.meta.them].sort() as p (p)}
        <span class="who {ink(p)}"><span class="sw"></span>{p}</span>
      {/each}
    {/if}
    <span class="lt parent">reply</span>
    <span class="lt duplicates">duplicates</span>
    <span class="lt see_also">see also</span>
    <span class="lt contradicts">contradicts</span>
    <span class="lt answers">answers</span>
    <span class="lt generalises">generalises</span>
    <span class="lt resolves">resolves</span>
    <span class="hl on">new</span>
    <span class="faded">faded: parked or resolved</span>
    <span>double border: loose end</span>
  </div>

  {#if error}
    <p class="notice error">Couldn't load the tree: {error}</p>
  {/if}
  <div class="canvas" bind:this={container} role="img" aria-label="Graph of the conversation. Use the outline for keyboard navigation."></div>

  {#if hovered}
    <div class="hover {ink(hovered.author)}">
      <strong>{hovered.title}</strong>
      <span class="meta-line"><span class="mono">{hovered.id}</span><span class="kind">{hovered.kind ?? "no kind"}</span><span>{hovered.eff_status}</span></span>
      {#if hovered.summary}<span class="s">{hovered.summary}</span>{/if}
    </div>
  {/if}
</div>

<style>
  .graph-page {
    position: relative;
    height: calc(100vh - 3.1rem);
    display: flex;
    flex-direction: column;
  }
  .toolbar {
    display: flex;
    align-items: center;
    gap: 1.2rem;
    flex-wrap: wrap;
    padding: 0.8rem 1.5rem 0.4rem;
  }
  .toolbar .eyebrow {
    margin: 0;
  }
  .scope {
    display: flex;
    gap: 1rem;
    font-size: 0.9rem;
  }
  .scope a {
    color: var(--muted);
  }
  .scope .on,
  .scope a.on {
    color: var(--text);
  }
  .toggle {
    font-size: 0.88rem;
    color: var(--muted);
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem 1.1rem;
    align-items: center;
    padding: 0 1.5rem 0.5rem;
    font-size: 0.8rem;
    color: var(--muted);
    border-bottom: 1px solid var(--rule);
  }
  .who {
    display: inline-flex;
    gap: 0.35rem;
    align-items: center;
    font-family: var(--font-mono);
    color: var(--ink);
    font-weight: 600;
  }
  .sw {
    width: 0.9rem;
    height: 0.65rem;
    border: 2px solid var(--ink);
    border-radius: 3px;
  }
  .faded {
    opacity: 0.6;
  }
  .canvas {
    flex: 1;
    min-height: 20rem;
  }
  .hover {
    position: absolute;
    left: 1.5rem;
    bottom: 1.2rem;
    max-width: 26rem;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-left: 3px solid var(--ink);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    padding: 0.6rem 0.8rem;
    display: grid;
    gap: 0.2rem;
    pointer-events: none;
  }
  .hover strong {
    font-family: var(--font-read);
    font-weight: 600;
  }
  .hover .s {
    font-family: var(--font-read);
    font-style: italic;
    font-size: 0.88rem;
    color: var(--muted);
  }
</style>
