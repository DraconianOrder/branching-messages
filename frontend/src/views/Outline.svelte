<script lang="ts">
  import { tick as svelteTick } from "svelte";
  import type { Brief, TreePayload } from "../lib/api";
  import { app, go } from "../lib/state.svelte";
  import { loadTree, treeStore } from "../lib/tree.svelte";
  import { ink } from "../lib/ink.svelte";

  let { focus }: { focus?: string } = $props();

  interface Row {
    key: string;
    id: string;
    depth: number;
    ref: boolean; // a synthesis shown under its second parent
    hasChildren: boolean;
    parentKey: string | null;
  }

  // collapsed state per node id, remembered between visits
  const STORE = "outline-folds";
  let folds = $state<Record<string, boolean>>(JSON.parse(localStorage.getItem(STORE) || "{}"));
  $effect(() => localStorage.setItem(STORE, JSON.stringify(folds)));

  let error = $state<string | null>(null);
  $effect(() => {
    void app.tick;
    loadTree().catch((e) => (error = e.message));
  });
  const tree = $derived(treeStore.tree);

  function isCollapsed(t: TreePayload, id: string): boolean {
    if (id in folds) return folds[id];
    const n = t.nodes[id];
    // by default fold away parked and resolved subtrees
    return n.status === "parked" || n.status === "resolved";
  }

  const rows = $derived.by((): Row[] => {
    const t = tree;
    if (!t) return [];
    const out: Row[] = [];
    const visit = (id: string, depth: number, parentKey: string | null, via: string | null) => {
      const n = t.nodes[id];
      const isRef = via !== null && n.parents.length > 1 && n.dominant_parent !== via;
      const key = parentKey ? `${parentKey}/${id}` : id;
      out.push({ key, id, depth, ref: isRef, hasChildren: !isRef && n.children.length > 0, parentKey });
      if (isRef || isCollapsed(t, id)) return;
      for (const c of n.children) visit(c, depth + 1, key, id);
    };
    const attached = t.top_roots.filter((r) => !t.nodes[r].unattached);
    const loose = t.top_roots.filter((r) => t.nodes[r].unattached);
    for (const r of attached) visit(r, 0, null, null);
    for (const r of loose) visit(r, 0, null, null);
    return out;
  });

  const firstUnattached = $derived(rows.findIndex((r) => r.depth === 0 && tree?.nodes[r.id].unattached));

  let selected = $state(0);
  let listEl = $state<HTMLElement | null>(null);

  // ?focus=<id>: unfold its ancestors and select it
  $effect(() => {
    const t = tree;
    if (!t || !focus || !(focus in t.nodes)) return;
    let cur: string | null = t.nodes[focus].dominant_parent;
    const seen = new Set<string>();
    while (cur && !seen.has(cur)) {
      seen.add(cur);
      if (isCollapsed(t, cur)) folds[cur] = false;
      cur = t.nodes[cur].dominant_parent;
    }
    void svelteTick().then(() => {
      const i = rows.findIndex((r) => r.id === focus && !r.ref);
      if (i >= 0) select(i);
    });
  });

  function select(i: number) {
    selected = Math.max(0, Math.min(rows.length - 1, i));
    void svelteTick().then(() => {
      const el = listEl?.querySelector<HTMLElement>(`[data-index="${selected}"]`);
      el?.scrollIntoView({ block: "nearest" });
      el?.focus({ preventScroll: true });
    });
  }

  function toggle(id: string, open?: boolean) {
    if (!tree) return;
    const now = isCollapsed(tree, id);
    const next = open === undefined ? !now : !open;
    folds[id] = next;
  }

  function onKey(e: KeyboardEvent) {
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.metaKey || e.ctrlKey || e.altKey) return;
    const row = rows[selected];
    if (!row) return;
    switch (e.key) {
      case "j":
      case "ArrowDown":
        select(selected + 1);
        break;
      case "k":
      case "ArrowUp":
        select(selected - 1);
        break;
      case "l":
      case "ArrowRight":
        if (row.hasChildren && tree && isCollapsed(tree, row.id)) toggle(row.id, true);
        else if (row.hasChildren) select(selected + 1);
        break;
      case "h":
      case "ArrowLeft":
        if (row.hasChildren && tree && !isCollapsed(tree, row.id)) toggle(row.id, false);
        else if (row.parentKey) {
          const p = rows.findIndex((r) => r.key === row.parentKey);
          if (p >= 0) select(p);
        }
        break;
      case "Enter":
        go(`/node/${row.id}`);
        break;
      case "g":
        select(0);
        break;
      case "G":
        select(rows.length - 1);
        break;
      default:
        return;
    }
    e.preventDefault();
  }

  function setAll(collapsed: boolean) {
    if (!tree) return;
    const next: Record<string, boolean> = {};
    for (const [id, n] of Object.entries(tree.nodes)) if (n.children.length) next[id] = collapsed;
    folds = next;
  }

  function statusText(n: Brief): string | null {
    if (n.status && n.status !== "open") return n.status;
    return null;
  }
</script>

<svelte:window onkeydown={onKey} />

<div class="page wide">
  <div class="top">
    <h1 class="eyebrow">Outline</h1>
    <div class="row-actions">
      <button class="btn quiet" onclick={() => setAll(false)}>Unfold all</button>
      <button class="btn quiet" onclick={() => setAll(true)}>Fold all</button>
    </div>
    <p class="keys"><kbd>j</kbd> <kbd>k</kbd> move · <kbd>h</kbd> <kbd>l</kbd> fold · <kbd>Enter</kbd> open</p>
  </div>

  {#if error}
    <p class="notice error">Couldn't load the tree: {error}</p>
  {:else if !tree}
    <p class="empty">Reading the conversation…</p>
  {:else if !rows.length}
    <p class="empty">The repo has no nodes yet. Write one with <a href="#/write">Write a node</a>.</p>
  {:else}
    <div class="legend">
      <span><span class="ring"></span> loose end (open leaf)</span>
      <span><span class="hl on">highlighted</span> new since you last looked</span>
      <span class="dimmed">faded: parked or resolved</span>
    </div>
    <ul class="tree" role="tree" aria-label="Conversation outline" bind:this={listEl}>
      {#each rows as row, i (row.key)}
        {@const n = tree.nodes[row.id]}
        {#if i === firstUnattached}
          <li class="divider" role="none">Unattached: the parent link is broken</li>
        {/if}
        <li
          role="treeitem"
          aria-level={row.depth + 1}
          aria-expanded={row.hasChildren ? !isCollapsed(tree, row.id) : undefined}
          aria-selected={i === selected}
          tabindex={i === selected ? 0 : -1}
          data-index={i}
          class="row {ink(n.author)}"
          class:selected={i === selected}
          class:unread={n.unread}
          class:quiet={n.eff_status === "parked" || n.eff_status === "resolved"}
          class:ref={row.ref}
          style="--depth: {row.depth}"
          onclick={() => select(i)}
          ondblclick={() => go(`/node/${row.id}`)}
          onkeydown={() => {}}
        >
          <span class="guides" aria-hidden="true"></span>
          {#if row.hasChildren}
            <button class="caret" tabindex="-1" aria-label={isCollapsed(tree, row.id) ? "Unfold" : "Fold"} onclick={(e) => { e.stopPropagation(); toggle(row.id); }}>
              {isCollapsed(tree, row.id) ? "▸" : "▾"}
            </button>
          {:else}
            <span class="caret none" aria-hidden="true"></span>
          {/if}
          <span class="thread" aria-hidden="true"></span>
          <span class="body">
            {#if row.ref}
              <span class="title"><a href="#/node/{row.id}" tabindex="-1">↪ {n.title}</a></span>
              <span class="meta">synthesis, also under {n.dominant_parent && tree.nodes[n.dominant_parent] ? tree.nodes[n.dominant_parent].title : "its other parent"}</span>
            {:else}
              <span class="title"><a href="#/node/{row.id}" tabindex="-1"><span class="hl">{n.title}</span></a></span>
              <span class="meta">
                <span class="stamp">{n.author ?? "??"}</span>
                <span class="kind {n.kind ?? 'missing'}">{n.kind ?? "no kind"}</span>
                {#if statusText(n)}<span class="status {n.status}">{statusText(n)}</span>{/if}
                {#if n.open_leaf}<span class="ring" title="loose end"></span>{/if}
                {#if n.problem}<span class="flag {n.problem}">{n.problem === "error" ? "problem" : "warning"}</span>{/if}
                {#if isCollapsed(tree, row.id) && n.children.length}<span class="folded">{n.children.length} hidden</span>{/if}
                <span class="mono id">{n.id}</span>
              </span>
            {/if}
          </span>
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .top {
    display: flex;
    align-items: baseline;
    gap: 1rem;
    flex-wrap: wrap;
    margin-bottom: 0.8rem;
  }
  .top h1 {
    margin: 0;
  }
  .keys {
    margin: 0 0 0 auto;
    font-size: 0.8rem;
    color: var(--faint);
  }
  .legend {
    display: flex;
    gap: 1.4rem;
    flex-wrap: wrap;
    font-size: 0.8rem;
    color: var(--muted);
    margin-bottom: 0.8rem;
    align-items: center;
  }
  .legend > span {
    display: inline-flex;
    gap: 0.4rem;
    align-items: center;
  }
  .dimmed {
    opacity: 0.6;
  }
  .tree {
    list-style: none;
    margin: 0;
    padding: 0;
    border-top: 1px solid var(--rule);
  }
  .row {
    position: relative;
    display: flex;
    align-items: flex-start;
    gap: 0.35rem;
    padding: 0.28rem 0.5rem 0.28rem calc(var(--depth) * 1.35rem + 0.25rem);
    border-bottom: 1px solid color-mix(in srgb, var(--rule) 55%, transparent);
    cursor: default;
    outline: none;
  }
  .row:hover {
    background: var(--ink-wash);
  }
  .row.selected {
    background: var(--sunken);
    box-shadow: inset 2px 0 0 var(--text);
  }
  .row:focus-visible {
    box-shadow:
      inset 2px 0 0 var(--text),
      inset 0 0 0 2px var(--focus);
  }
  .row.quiet .body {
    opacity: 0.55;
  }
  /* faint vertical guides, one per depth level */
  .guides {
    position: absolute;
    inset: 0 auto 0 0;
    width: calc(var(--depth) * 1.35rem + 0.25rem);
    background-image: repeating-linear-gradient(to right, transparent 0 0.6rem, var(--rule) 0.6rem calc(0.6rem + 1px), transparent calc(0.6rem + 1px) 1.35rem);
    pointer-events: none;
  }
  .caret {
    width: 1.1rem;
    flex: none;
    border: 0;
    background: none;
    padding: 0;
    cursor: pointer;
    color: var(--muted);
    font-size: 0.8rem;
    line-height: 1.6rem;
  }
  .caret.none {
    display: inline-block;
  }
  /* the author's ink thread: down the tree, the two inks braid */
  .thread {
    flex: none;
    width: 3px;
    align-self: stretch;
    background: var(--ink);
    border-radius: 2px;
    margin-right: 0.45rem;
  }
  .ref .thread {
    background: repeating-linear-gradient(var(--ink) 0 3px, transparent 3px 6px);
  }
  .body {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    gap: 0.1rem 0.8rem;
    min-width: 0;
    flex: 1;
  }
  .title {
    font-family: var(--font-read);
    font-size: 0.98rem;
    line-height: 1.6rem;
  }
  .title a {
    text-decoration: none;
  }
  .title a:hover {
    text-decoration: underline;
  }
  .ref .title {
    font-style: italic;
    color: var(--muted);
  }
  .meta {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.8rem;
    color: var(--muted);
  }
  .stamp {
    font-size: 0.66rem;
    height: 1.3em;
  }
  .id {
    color: var(--faint);
    font-size: 0.74rem;
  }
  .ring {
    display: inline-block;
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    border: 1.5px solid var(--ink, var(--text));
  }
  .legend .ring {
    border-color: var(--text);
  }
  .folded {
    color: var(--faint);
  }
  .flag {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    color: var(--warn);
  }
  .flag.error {
    color: var(--danger);
  }
  .divider {
    padding: 1rem 0 0.3rem;
    font-size: 0.78rem;
    font-weight: 600;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--danger);
    border-bottom: 1px solid var(--rule);
  }
</style>
