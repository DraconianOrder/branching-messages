<script lang="ts">
  import { get } from "../lib/api";
  import { app, go } from "../lib/state.svelte";
  import { loadTree, treeStore } from "../lib/tree.svelte";
  import { propose } from "../lib/dialog.svelte";
  import MarkdownEditor from "../components/MarkdownEditor.svelte";
  import NodePicker from "../components/NodePicker.svelte";

  let { parent }: { parent?: string } = $props();

  interface Ctx {
    next_id: string;
    round: string;
    today: string;
    me: string;
    them: string;
    fanout_cap: number;
    round_branches: string[];
  }

  const KINDS = [
    { k: "point", help: "A claim, idea, explanation or observation." },
    { k: "question", help: "Asks the other person something; they'll owe an answer." },
    { k: "answer", help: "Replies to a question. Its parent is the question." },
    { k: "conclusion", help: "Proposes how a branch ends. The other person agrees or replies." },
    { k: "aside", help: "A tangent worth keeping, not expecting a reply." },
  ];
  const LINKS = [
    { k: "see_also", label: "See also", help: "related to an older node in another branch" },
    { k: "answers", label: "Answers", help: "answers a question that lives in another branch" },
    { k: "contradicts", label: "Contradicts", help: "disagrees with an older node" },
    { k: "generalises", label: "Generalises", help: "states a general case of an older point" },
    { k: "duplicates", label: "Duplicates", help: "makes the same point as an older node" },
  ];

  let ctx = $state<Ctx | null>(null);
  let kind = $state("point");
  let parents = $state<string[]>([]);
  $effect(() => {
    parents = parent ? [parent] : [];
  });
  let title = $state("");
  let body = $state("");
  let round = $state("");
  let decline = $state(true);
  let resolves = $state<string[]>([]);
  let links = $state<Record<string, string[]>>({ see_also: [], answers: [], contradicts: [], generalises: [], duplicates: [] });
  let error = $state<string | null>(null);

  $effect(() => {
    void app.tick;
    loadTree().catch(() => {});
    get<Ctx>("/api/write/context")
      .then((c) => {
        ctx = c;
        if (!round) round = c.round;
      })
      .catch((e) => (error = e.message));
  });

  const tree = $derived(treeStore.tree);
  const words = $derived(title.trim() ? title.trim().split(/\s+/).length : 0);
  const parentNodes = $derived(tree ? parents.map((p) => tree.nodes[p]).filter(Boolean) : []);
  const defaultRoot = $derived(parentNodes[0]?.branch_root ?? null);
  const declining = $derived(
    kind !== "aside" && ctx
      ? parentNodes.filter((p) => p.kind === "conclusion" && !p.agreed_by.includes(ctx!.me) && tree && tree.nodes[p.branch_root]?.status === "resolving")
      : [],
  );
  const kindWarning = $derived.by(() => {
    if (kind === "answer" && parentNodes[0] && parentNodes[0].kind !== "question") return "An answer's parent is normally a question.";
    if ((kind === "answer" || kind === "conclusion") && !parents.length) return `An ${kind} needs a parent.`;
    return null;
  });

  function review() {
    error = null;
    const payload = {
      title,
      kind,
      body,
      parents,
      round: round.trim() || null,
      decline,
      resolves: kind === "conclusion" && resolves.length ? resolves : null,
      links: Object.fromEntries(Object.entries(links).filter(([, v]) => v.length)),
    };
    propose("/api/actions/new-node/preview", payload, {
      confirmLabel: "Write the node",
      onDone: (r) => go(`/node/${r.node_id}`),
    });
  }
</script>

<div class="page wide">
  <header class="head">
    <p class="eyebrow">Write a node by hand</p>
    <h1>One point, in your own words</h1>
    <p class="intro">
      For when you're not using Claude. This writes one node file, following the schema's Writing by Hand rules, and adds a <code>manual</code> line to the log.
      {#if ctx}It will be <code>{ctx.next_id}</code>, dated {ctx.today}.{/if}
    </p>
  </header>

  {#if error}<p class="notice error">{error}</p>{/if}

  <form
    class="form"
    onsubmit={(e) => {
      e.preventDefault();
      review();
    }}
  >
    <fieldset class="kinds">
      <legend>Kind</legend>
      {#each KINDS as k (k.k)}
        <label class="kind-opt" class:on={kind === k.k}>
          <input type="radio" name="kind" value={k.k} bind:group={kind} />
          <span class="k">{k.k}</span>
          <span class="h">{k.help}</span>
        </label>
      {/each}
    </fieldset>

    <div class="cols">
      <div class="col">
        <NodePicker id="parent-pick" label="Replying to (one parent, or two for a synthesis)" bind:value={parents} max={2} placeholder="Search for the node you're answering" />
        {#if !parents.length}
          <p class="note">No parent: this starts a new top-level branch, with <code>status: open</code>.</p>
        {:else if parents.length === 2}
          <p class="note">Two parents: a synthesis that joins two branches.</p>
        {/if}
        {#if kindWarning}<p class="note warn">{kindWarning}</p>{/if}
        {#if kind === "question" && ctx}
          <p class="note">A question sets <code>awaiting: {ctx.them}</code>, so it shows up on {ctx.them}'s list.</p>
        {/if}
        {#if declining.length}
          <label class="check">
            <input type="checkbox" bind:checked={decline} />
            <span>This reply declines <em>{declining[0].title}</em>: set its branch back to open and log <code>resolve DECLINED</code>.</span>
          </label>
        {/if}
        {#if kind === "conclusion"}
          <div class="sub">
            <NodePicker id="resolves-pick" label="Resolves (the branch root it closes)" bind:value={resolves} max={1} placeholder={defaultRoot && tree ? `Default: ${tree.nodes[defaultRoot].title}` : "Pick the branch root"} />
            <p class="note">You'll be in <code>agreed_by</code>, and the branch moves to <em>resolving</em> until {ctx?.them ?? "they"} agree.</p>
          </div>
        {/if}
      </div>
      <div class="col">
        <label class="field">
          <span>Title <span class="opt">states the point, at most 10 words, sentence case</span></span>
          <input type="text" bind:value={title} required maxlength="160" placeholder="e.g. Feedback trades gain for bandwidth" />
          <span class="count" class:over={words > 10}>{words} / 10 words</span>
        </label>
        <label class="field">
          <span>Round</span>
          <input type="text" bind:value={round} class="mono" />
          <span class="count">Today's round is reused until it's pushed; then the next is <code>-b</code>, <code>-c</code>…</span>
        </label>
        {#if ctx && ctx.round_branches.length}
          <p class="note">This round has opened {ctx.round_branches.length} new branch{ctx.round_branches.length === 1 ? "" : "es"} so far (cap {ctx.fanout_cap}).</p>
        {/if}
      </div>
    </div>

    <MarkdownEditor id="node-body" label="Body: one point, verbatim" bind:value={body} rows={12} placeholder="Write the point. One point per node; write more nodes for more points." />

    <details class="links">
      <summary>Typed links <span class="opt">optional, pointing back at older nodes</span></summary>
      <div class="link-grid">
        {#each LINKS as l (l.k)}
          <div>
            <NodePicker id="link-{l.k}" label={l.label} bind:value={links[l.k]} max={6} placeholder={l.help} />
          </div>
        {/each}
      </div>
    </details>

    <div class="bar">
      <button class="btn primary" type="submit" disabled={!title.trim() || !body.trim()}>Review the file…</button>
      <span class="hint">Nothing is written until you confirm the exact file changes.</span>
    </div>
  </form>
</div>

<style>
  .head h1 {
    font-size: 1.8rem;
    margin: 0 0 0.4rem;
  }
  .intro {
    color: var(--muted);
    max-width: 48rem;
    margin: 0 0 1.4rem;
  }
  .form {
    display: grid;
    gap: 1.4rem;
  }
  .kinds {
    border: 0;
    padding: 0;
    margin: 0;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(10.5rem, 1fr));
    gap: 0.5rem;
  }
  .kinds legend {
    font-size: 0.85rem;
    font-weight: 500;
    margin-bottom: 0.4rem;
  }
  .kind-opt {
    display: grid;
    gap: 0.15rem;
    padding: 0.55rem 0.7rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    cursor: pointer;
    background: var(--surface);
  }
  .kind-opt.on {
    border-color: var(--text);
    box-shadow: inset 0 0 0 1px var(--text);
  }
  .kind-opt input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  .kind-opt:has(input:focus-visible) {
    outline: 2px solid var(--focus);
    outline-offset: 2px;
  }
  .kind-opt .k {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-weight: 600;
    font-size: 1rem;
  }
  .kind-opt .h {
    font-size: 0.78rem;
    color: var(--muted);
    line-height: 1.35;
  }
  .cols {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.4rem;
    align-items: start;
  }
  @media (max-width: 860px) {
    .cols {
      grid-template-columns: 1fr;
    }
  }
  .col {
    display: grid;
    gap: 0.8rem;
  }
  .field {
    display: grid;
    gap: 0.3rem;
    font-size: 0.85rem;
    font-weight: 500;
  }
  .field input {
    padding: 0.45rem 0.6rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    background: var(--surface);
    font-weight: 400;
  }
  .field input:not(.mono) {
    font-family: var(--font-read);
    font-size: 1.02rem;
  }
  .opt {
    font-weight: 400;
    color: var(--faint);
  }
  .count {
    font-weight: 400;
    font-size: 0.78rem;
    color: var(--faint);
  }
  .count.over {
    color: var(--warn);
  }
  .note {
    font-size: 0.83rem;
    color: var(--muted);
    margin: 0;
  }
  .note.warn {
    color: var(--warn);
  }
  .check {
    display: flex;
    gap: 0.5rem;
    align-items: flex-start;
    font-size: 0.88rem;
    padding: 0.6rem 0.7rem;
    border: 1px solid var(--warn);
    background: var(--warn-wash);
    border-radius: var(--radius);
  }
  .sub {
    display: grid;
    gap: 0.4rem;
  }
  .links summary {
    cursor: pointer;
    font-size: 0.9rem;
  }
  .link-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(18rem, 1fr));
    gap: 1rem;
    margin-top: 0.8rem;
  }
  .bar {
    display: flex;
    gap: 1rem;
    align-items: center;
  }
  .hint {
    font-size: 0.82rem;
    color: var(--faint);
  }
</style>
