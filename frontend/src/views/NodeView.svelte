<script lang="ts">
  import { get, ApiError, type NodePayload, type LinkRef } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import { ink } from "../lib/ink.svelte";
  import { fmtDate, codeify } from "../lib/format";
  import Markdown from "../components/Markdown.svelte";
  import NodeLine from "../components/NodeLine.svelte";
  import NodeActions from "../components/NodeActions.svelte";

  let { id }: { id: string } = $props();

  let data = $state<NodePayload | null>(null);
  let error = $state<string | null>(null);
  let missing = $state(false);

  $effect(() => {
    void app.tick;
    get<NodePayload>(`/api/nodes/${encodeURIComponent(id)}`)
      .then((d) => {
        data = d;
        error = null;
        missing = false;
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 404) missing = true;
        else error = e.message;
      });
  });

  function groupLinks(links: LinkRef[]): [string, LinkRef[]][] {
    const m = new Map<string, LinkRef[]>();
    for (const l of links) {
      if (!m.has(l.type)) m.set(l.type, []);
      m.get(l.type)!.push(l);
    }
    return [...m.entries()];
  }

  const LT_LABEL: Record<string, string> = {
    duplicates: "duplicates",
    see_also: "see also",
    contradicts: "contradicts",
    answers: "answers",
    generalises: "generalises",
    resolves: "resolves",
    mention: "mentions",
  };
  const LT_BACK: Record<string, string> = {
    duplicates: "duplicated by",
    see_also: "see also from",
    contradicts: "contradicted by",
    answers: "answered by",
    generalises: "generalised by",
    resolves: "resolved by",
    mention: "mentioned in",
  };

  const crumbs = $derived(data ? data.ancestors : []);
  const shortCrumbs = $derived(crumbs.length > 4 ? [crumbs[0], null, ...crumbs.slice(-2)] : crumbs);
</script>

<div class="page">
  {#if missing}
    <p class="notice warn">There's no node <code>{id}</code>. It may have been renamed or deleted, or the link has a typo.</p>
  {:else if error}
    <p class="notice error">Couldn't load {id}: {error}</p>
  {:else if !data}
    <p class="empty">Loading {id}…</p>
  {:else}
    {@const n = data}
    <nav class="crumbs" aria-label="Path from the top-level root">
      {#each shortCrumbs as c, i (c ? c.id : `gap${i}`)}
        {#if c}
          <a href="#/node/{c.id}" class={ink(c.author)}>{c.title}</a>
        {:else}
          <a href="#/branch/{n.id}" title="Show the whole path">…</a>
        {/if}
        <span class="sep" aria-hidden="true">›</span>
      {/each}
      <span class="here">{n.id}</span>
    </nav>

    <article class="node {ink(n.author)}" class:unread={n.unread}>
      <header>
        <div class="kicker">
          <span class="stamp">{n.author ?? "??"}</span>
          <span class="kind {n.kind ?? 'missing'}">{n.kind ?? "no kind"}</span>
          {#if n.status && n.status !== "open"}<span class="status {n.status}">{n.status}</span>{:else if !n.status && n.eff_status !== "open"}<span class="status {n.eff_status}">in {n.eff_status} branch</span>{/if}
          {#if n.open_leaf}<span class="leaf">loose end</span>{/if}
          {#if n.unread}<span class="new">new</span>{/if}
        </div>
        <h1><span class="hl">{n.title}</span></h1>
        <p class="meta-line">
          <span class="mono">{n.id}</span>
          <span>{fmtDate(n.created)}</span>
          {#if n.round}<span class="mono">{n.round}</span>{/if}
          {#if n.kind === "question" && n.awaiting}<span>awaiting <strong class={ink(n.awaiting)}>{n.awaiting}</strong>{#if n.answered} · answered{/if}</span>{/if}
          {#if n.status === "parked" && n.parked_by}<span>parked by {n.parked_by} on {fmtDate(n.parked_on)}</span>{/if}
          {#if n.kind === "conclusion"}<span>agreed by {n.agreed_by.length ? n.agreed_by.join(", ") : "nobody yet"}</span>{/if}
          <a href="#/branch/{n.id}">branch view</a>
          <a href="#/outline?focus={n.id}">in outline</a>
        </p>
      </header>

      {#if n.problems.length}
        <div class="notice {n.problems.some((p) => p.severity === 'error') ? 'error' : 'warn'} problems">
          <strong>This file has {n.problems.length === 1 ? "a problem" : `${n.problems.length} problems`}</strong> <span class="mono">{n.path}</span>
          <ul>
            {#each n.problems as p, i (i)}<li>{@html codeify(p.message)}</li>{/each}
          </ul>
        </div>
      {/if}

      <Markdown src={n.body} class="body" />

      {#if n.summary}
        <p class="summary"><span class="eyebrow">Summary{n.summary_by ? ` by ${n.summary_by}` : ""}</span> {n.summary}</p>
      {/if}

      <NodeActions node={n} />
    </article>

    {#if n.kind === "conclusion" && n.conclusion_roots.length}
      <section class="section">
        <header><h2>Resolves</h2></header>
        {#each n.conclusion_roots as r (r.id)}<NodeLine n={r} />{/each}
      </section>
    {/if}

    <section class="section">
      <header><h2>Replies to</h2><span class="count">{n.parent_nodes.length + n.missing_parents.length}</span>{#if n.parent_nodes.length > 1}<span class="aside">a synthesis of two branches</span>{/if}</header>
      {#each n.parent_nodes as p (p.id)}<NodeLine n={p} />{/each}
      {#each n.missing_parents as p (p.id)}
        <p class="broken">Parent <code>[[{p.id}{p.display ? "|" + p.display : ""}]]</code> doesn't exist.{#if p.suggest} The title matches this node; the id may be a typo:{/if}</p>
        {#if p.suggest}<NodeLine n={p.suggest} />{/if}
      {/each}
      {#if !n.parent_nodes.length && !n.missing_parents.length}<p class="empty">A top-level root: it starts a branch of its own.</p>{/if}
    </section>

    <section class="section">
      <header><h2>Replies</h2><span class="count">{n.child_nodes.length}</span></header>
      {#each n.child_nodes as c (c.id)}<NodeLine n={c} summary />{/each}
      {#if !n.child_nodes.length}<p class="empty">No replies yet.</p>{/if}
    </section>

    {#if n.links_out.length || n.backlinks.length}
      <section class="section">
        <header><h2>Links</h2><span class="count">{n.links_out.length + n.backlinks.length}</span></header>
        <div class="links">
          {#each groupLinks(n.links_out) as [type, links] (type)}
            <div class="linkgroup">
              <span class="lt {type}">{LT_LABEL[type] ?? type}</span>
              {#each links as l, i (i)}
                {#if l.node}<NodeLine n={l.node} />{:else}<p class="broken"><code>[[{l.missing}]]</code> doesn't exist.</p>{/if}
              {/each}
            </div>
          {/each}
          {#each groupLinks(n.backlinks) as [type, links] (type)}
            <div class="linkgroup">
              <span class="lt {type}">{LT_BACK[type] ?? type}</span>
              {#each links as l, i (i)}{#if l.node}<NodeLine n={l.node} />{/if}{/each}
            </div>
          {/each}
        </div>
      </section>
    {/if}

    <section class="section">
      <details class="fm">
        <summary>Frontmatter <span class="mono">{n.path}</span></summary>
        <table>
          <tbody>
            {#each n.meta as [k, v] (k)}
              <tr><th>{k}</th><td class="mono">{typeof v === "string" ? v : JSON.stringify(v)}</td></tr>
            {/each}
          </tbody>
        </table>
        {#if n.raw}<p class="meta-line">Draft: <span class="mono">{n.raw}</span></p>{/if}
      </details>
    </section>
  {/if}
</div>

<style>
  .crumbs {
    display: flex;
    flex-wrap: wrap;
    gap: 0.3rem 0.45rem;
    font-size: 0.82rem;
    color: var(--muted);
    margin-bottom: 1.6rem;
  }
  .crumbs a {
    text-decoration: none;
    max-width: 16rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    border-bottom: 1.5px solid var(--ink);
  }
  .crumbs a:hover {
    color: var(--text);
  }
  .sep {
    color: var(--faint);
  }
  .here {
    font-family: var(--font-mono);
    color: var(--faint);
  }
  .node {
    border-left: 3px solid var(--ink);
    padding-left: 1.4rem;
    margin-left: -1.55rem;
  }
  .kicker {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    flex-wrap: wrap;
  }
  h1 {
    font-size: 2rem;
    line-height: 1.18;
    margin: 0.55rem 0 0.5rem;
    font-variation-settings: "opsz" 48;
    text-wrap: balance;
  }
  header .meta-line {
    margin: 0 0 1.6rem;
  }
  header .meta-line strong {
    color: var(--ink);
    font-family: var(--font-mono);
  }
  .leaf {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    color: var(--ink);
  }
  .new {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-weight: 600;
    background: var(--hl);
    padding: 0 0.35em;
    border-radius: 3px;
  }
  .problems {
    margin-bottom: 1.4rem;
  }
  .problems ul {
    margin: 0.3rem 0 0;
    padding-left: 1.2rem;
  }
  .summary {
    margin: 1.6rem 0 0;
    font-family: var(--font-read);
    font-style: italic;
    color: var(--muted);
    font-size: 0.95rem;
  }
  .summary .eyebrow {
    font-style: normal;
    margin-right: 0.4rem;
  }
  .broken {
    color: var(--danger);
    font-size: 0.9rem;
  }
  .linkgroup {
    margin: 0.7rem 0;
  }
  .fm summary {
    cursor: pointer;
    color: var(--muted);
    font-size: 0.85rem;
  }
  .fm summary .mono {
    color: var(--faint);
    margin-left: 0.5rem;
  }
  .fm table {
    border-collapse: collapse;
    margin-top: 0.6rem;
    font-size: 0.82rem;
    width: 100%;
  }
  .fm th {
    text-align: left;
    font-weight: 500;
    color: var(--muted);
    padding: 0.2rem 1rem 0.2rem 0;
    vertical-align: top;
    white-space: nowrap;
  }
  .fm td {
    padding: 0.2rem 0;
    word-break: break-word;
  }
</style>
