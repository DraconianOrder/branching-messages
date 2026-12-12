<script lang="ts">
  import { get, ApiError, type BranchPayload } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import { ink } from "../lib/ink.svelte";
  import { fmtDate, plural } from "../lib/format";
  import Markdown from "../components/Markdown.svelte";
  import SubTree from "../components/SubTree.svelte";

  let { id }: { id: string } = $props();

  let data = $state<BranchPayload | null>(null);
  let error = $state<string | null>(null);
  let mode = $state<"tree" | "transcript">((localStorage.getItem("branch-mode") as "tree" | "transcript") || "tree");
  $effect(() => localStorage.setItem("branch-mode", mode));

  $effect(() => {
    void app.tick;
    get<BranchPayload>(`/api/branch/${encodeURIComponent(id)}`)
      .then((d) => {
        data = d;
        error = null;
      })
      .catch((e) => (error = e instanceof ApiError && e.status === 404 ? `There's no node ${id}.` : e.message));
  });

  // transcript entries, with a divider wherever the round changes
  const entries = $derived.by(() => {
    if (!data) return [];
    let last: string | null = null;
    return data.transcript.map((t) => {
      const newRound = t.round !== last;
      last = t.round;
      return { ...t, newRound };
    });
  });
  const titleOf = $derived(data ? Object.fromEntries(data.transcript.map((t) => [t.id, t.title])) : {});
</script>

<div class="page wide">
  {#if error}
    <p class="notice error">{error}</p>
  {:else if !data}
    <p class="empty">Loading the branch…</p>
  {:else}
    {@const d = data}
    <header class="head">
      <p class="eyebrow">Branch</p>
      <h1><a href="#/node/{d.focus.id}">{d.focus.title}</a></h1>
      <p class="meta-line">
        <span>{plural(d.subtree_size, "node")} from here down</span>
        <span>{plural(d.open_leaves.length, "loose end")}</span>
        <span>last activity {fmtDate(d.last_activity)}</span>
        <span>branch root <a href="#/node/{d.branch_root.id}">{d.branch_root.title}</a> <span class="status {d.branch_root.eff_status}">{d.branch_root.eff_status}</span></span>
        <a href="#/graph/{d.focus.id}">graph of this branch</a>
      </p>
    </header>

    <div class="grid">
      <div class="main">
        {#if d.ancestors.length}
          <section class="path" aria-label="Path from the top-level root">
            <p class="eyebrow">How we got here</p>
            <ol>
              {#each d.ancestors as a (a.id)}
                <li class={ink(a.author)}>
                  <a href="#/node/{a.id}" class="t">{a.title}</a>
                  {#if a.summary}<span class="s">{a.summary}</span>{/if}
                </li>
              {/each}
              <li class="{ink(d.focus.author)} here"><span class="t">{d.focus.title}</span></li>
            </ol>
          </section>
        {/if}

        <div class="tabs" role="tablist" aria-label="Reading mode">
          <button role="tab" aria-selected={mode === "tree"} class:on={mode === "tree"} onclick={() => (mode = "tree")}>Tree</button>
          <button role="tab" aria-selected={mode === "transcript"} class:on={mode === "transcript"} onclick={() => (mode = "transcript")}>Transcript</button>
        </div>

        {#if mode === "tree"}
          <div role="tabpanel">
            <ul class="subtree">
              <SubTree node={d.tree} focus={d.focus.id} />
            </ul>
          </div>
        {:else}
          <div class="transcript" role="tabpanel">
            <p class="hint">Every node on the path and below it, oldest first. Grey ones are context from above this branch.</p>
            {#each entries as t (t.id)}
              {#if t.newRound}
                <div class="round"><span class="mono">{t.round ?? "no round"}</span> <span>{fmtDate(t.created)}</span></div>
              {/if}
              <article class="letter {ink(t.author)}" class:context={!t.in_subtree} class:unread={t.unread}>
                <header>
                  <span class="stamp">{t.author ?? "??"}</span>
                  <a href="#/node/{t.id}" class="lt-title"><span class="hl">{t.title}</span></a>
                  <span class="kind {t.kind ?? 'missing'}">{t.kind ?? "no kind"}</span>
                  <span class="mono">{t.id}</span>
                </header>
                {#if t.parents.length}
                  <p class="re">
                    replying to {#each t.parents as p, i (p)}{#if i}&nbsp;and {/if}<a href="#/node/{p}">{titleOf[p] ?? p}</a>{/each}
                  </p>
                {/if}
                <Markdown src={t.body} />
              </article>
            {/each}
          </div>
        {/if}
      </div>

      <aside class="digest" aria-label="Digest">
        <p class="eyebrow">Digest <span class="by">by Claude, read-only</span></p>
        {#if d.digest}
          {#if d.digest.stale}
            <div class="notice warn stale">
              <strong>Out of date.</strong> Written as of {fmtDate(d.digest.last_activity)}; since then:
              <ul>{#each d.digest.reasons as r, i (i)}<li>{r}</li>{/each}</ul>
              Claude regenerates it on the next reply or tend.
            </div>
          {:else if d.digest.stale === null}
            <div class="notice">Can't tell if this is current: {d.digest.reasons.join("; ")}.</div>
          {:else}
            <p class="fresh">Current as of {fmtDate(d.digest.last_activity)}.</p>
          {/if}
          <Markdown src={d.digest.body} class="digest-body" />
          <p class="meta-line"><span class="mono">{d.digest.path}</span></p>
        {:else}
          <p class="empty">No digest for <em>{d.branch_root.title}</em>. Claude writes one once a branch has 3 nodes.</p>
        {/if}
      </aside>
    </div>
  {/if}
</div>

<style>
  .head h1 {
    font-size: 1.9rem;
    margin: 0 0 0.4rem;
    font-variation-settings: "opsz" 48;
  }
  .head h1 a {
    text-decoration: none;
  }
  .grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(16rem, 22rem);
    gap: 2.5rem;
    margin-top: 2rem;
    align-items: start;
  }
  @media (max-width: 900px) {
    .grid {
      grid-template-columns: 1fr;
    }
  }
  .path ol {
    list-style: none;
    margin: 0 0 2rem;
    padding: 0;
  }
  .path li {
    position: relative;
    padding: 0 0 0.75rem 1.3rem;
  }
  .path li::before {
    content: "";
    position: absolute;
    left: 0.2rem;
    top: 0.45rem;
    width: 0.5rem;
    height: 0.5rem;
    border-radius: 50%;
    background: var(--ink);
  }
  .path li:not(:last-child)::after {
    content: "";
    position: absolute;
    left: calc(0.45rem - 0.5px);
    top: 1.1rem;
    bottom: 0.1rem;
    border-left: 1px solid var(--rule-strong);
  }
  .path li.here::before {
    background: transparent;
    border: 2px solid var(--ink);
  }
  .path .t {
    font-family: var(--font-read);
    font-size: 0.98rem;
    text-decoration: none;
  }
  .path a.t:hover {
    text-decoration: underline;
  }
  .path .s {
    display: block;
    font-size: 0.82rem;
    color: var(--muted);
  }
  .here .t {
    font-weight: 600;
  }
  .tabs {
    display: flex;
    gap: 0.25rem;
    border-bottom: 1px solid var(--rule);
    margin-bottom: 1rem;
  }
  .tabs button {
    border: 0;
    background: none;
    padding: 0.4rem 0.8rem;
    cursor: pointer;
    color: var(--muted);
    font-size: 0.9rem;
  }
  .tabs button.on {
    color: var(--text);
    box-shadow: inset 0 -2px 0 var(--text);
  }
  .subtree {
    padding: 0;
    margin: 0;
  }
  .hint {
    font-size: 0.85rem;
    color: var(--faint);
    margin: 0 0 1rem;
  }
  .round {
    display: flex;
    gap: 0.8rem;
    align-items: baseline;
    font-size: 0.78rem;
    color: var(--faint);
    margin: 2rem 0 0.6rem;
    padding-bottom: 0.3rem;
    border-bottom: 1px dashed var(--rule-strong);
  }
  .letter {
    border-left: 3px solid var(--ink);
    padding: 0.2rem 0 0.2rem 1.1rem;
    margin: 0 0 1.6rem;
    max-width: var(--measure);
  }
  .letter.context {
    opacity: 0.6;
  }
  .letter header {
    display: flex;
    flex-wrap: wrap;
    gap: 0.6rem;
    align-items: center;
    margin-bottom: 0.3rem;
  }
  .lt-title {
    font-family: var(--font-read);
    font-weight: 600;
    font-size: 1.05rem;
    text-decoration: none;
  }
  .letter header .mono {
    color: var(--faint);
    font-size: 0.74rem;
  }
  .re {
    font-size: 0.8rem;
    color: var(--muted);
    margin: 0 0 0.6rem;
  }
  .digest {
    position: sticky;
    top: 4.5rem;
    background: var(--surface);
    border: 1px solid var(--rule);
    border-radius: var(--radius);
    padding: 1rem 1.1rem;
    max-height: calc(100vh - 6rem);
    overflow: auto;
  }
  .digest .by {
    text-transform: none;
    letter-spacing: 0;
    font-weight: 400;
    color: var(--faint);
    margin-left: 0.3rem;
  }
  .digest :global(.digest-body) {
    font-size: 0.92rem;
    line-height: 1.55;
  }
  .digest :global(.digest-body h1) {
    font-size: 1.05rem;
    margin-top: 0;
  }
  .stale {
    font-size: 0.85rem;
    margin-bottom: 1rem;
  }
  .stale ul {
    margin: 0.3rem 0;
    padding-left: 1.1rem;
  }
  .fresh {
    font-size: 0.85rem;
    color: var(--muted);
  }
</style>
