<script lang="ts">
  import { get, type HomePayload } from "../lib/api";
  import { app } from "../lib/state.svelte";
  import { fmtDate, plural, shortDate, codeify } from "../lib/format";
  import { ink } from "../lib/ink.svelte";
  import NodeLine from "../components/NodeLine.svelte";
  import Sparkline from "../components/Sparkline.svelte";
  import MarkSeen from "../components/MarkSeen.svelte";

  let data = $state<HomePayload | null>(null);
  let error = $state<string | null>(null);

  $effect(() => {
    void app.tick;
    get<HomePayload>("/api/home")
      .then((d) => {
        data = d;
        error = null;
      })
      .catch((e) => (error = e.message));
  });

  const owed = $derived(data ? data.awaiting_me.length + data.conclusions_awaiting_me.length : 0);
  const spark = $derived(
    data
      ? [
          ...data.frontier.history.map((h) => ({ label: shortDate(h.date) + (h.person ? " " + h.person : ""), value: h.after })),
          { label: "now", value: data.frontier.size, now: true },
        ]
      : [],
  );
  const errors = $derived(data ? data.problems.filter((p) => p.severity === "error") : []);
  const warnings = $derived(data ? data.problems.filter((p) => p.severity === "warning") : []);
</script>

<div class="page">
  {#if error}
    <p class="notice error">Couldn't load: {error}</p>
  {:else if !data}
    <p class="empty">Reading the conversation…</p>
  {:else}
    {@const d = data}
    <section class="hero" aria-label="Summary">
      <p class="eyebrow">{fmtDate(d.today)}{#if d.last_caught_up} · last caught up {fmtDate(d.last_caught_up)}{/if}</p>
      <p class="lede">
        {#if d.new_since_seen.count}
          Since you last looked, <span class="who {ink(d.them)}">{d.them}</span> added
          <a href="#new">{plural(d.new_since_seen.count, "node")}</a>
          in {plural(d.new_since_seen.rounds.length, "round")}.
        {:else}
          Nothing new from <span class="who {ink(d.them)}">{d.them}</span> since you last looked.
        {/if}
        {#if owed}
          You owe
          {#if d.awaiting_me.length}<a href="#owe">{plural(d.awaiting_me.length, "answer")}</a>{/if}{#if d.awaiting_me.length && d.conclusions_awaiting_me.length}&nbsp;and{/if}
          {#if d.conclusions_awaiting_me.length}<a href="#owe">{plural(d.conclusions_awaiting_me.length, "agreement")}</a>{/if}.
        {:else}
          Nothing is waiting on you.
        {/if}
        The conversation has <a href="#frontier">{plural(d.frontier.size, "loose end")}</a>.
      </p>
    </section>

    <section class="section" id="owe">
      <header><h2>You owe</h2><span class="count">{owed}</span><span class="aside">oldest first</span></header>
      {#each d.awaiting_me as n (n.id)}
        <NodeLine {n} age="waiting" branch />
      {/each}
      {#each d.conclusions_awaiting_me as n (n.id)}
        <NodeLine {n} age="ago" summary>
          {#snippet extra()}
            <span class="ask">agree or reply · closes <em>{n.roots.map((r) => r.title).join(", ")}</em></span>
          {/snippet}
        </NodeLine>
      {/each}
      {#if !owed}<p class="empty">No questions or conclusions are waiting on you.</p>{/if}
    </section>

    <section class="section" id="new">
      <header>
        <h2>New since you last looked</h2>
        <span class="count">{d.new_since_seen.count}</span>
        <span class="aside">{#if d.last_round_seen}after {d.last_round_seen}{:else}nothing marked as seen yet{/if}</span>
      </header>
      {#each d.new_since_seen.groups as g (g.root.id)}
        <div class="group">
          <p class="group-title">
            {#if g.root.unattached}
              <span class="label">unattached: its parent link is broken</span>
            {:else if g.nodes.length === 1 && g.nodes[0].id === g.root.id}
              <span class="label">a new branch</span>
            {:else}
              <a href="#/branch/{g.root.id}">{g.root.title}</a>
              {#if g.top_root.id !== g.root.id}<span class="under">under {g.top_root.title}</span>{/if}
            {/if}
          </p>
          {#each g.nodes as n (n.id)}
            <NodeLine {n} summary />
          {/each}
        </div>
      {/each}
      {#if !d.new_since_seen.count}<p class="empty">You're up to date.</p>{/if}
      <MarkSeen count={d.new_since_seen.count} rounds={d.new_since_seen.rounds} />
    </section>

    <section class="section" id="frontier">
      <header><h2>Frontier</h2><span class="count">{d.frontier.size}</span><span class="aside">open leaves, last {d.frontier.history.length} rounds and now</span></header>
      <div class="frontier">
        <Sparkline points={spark} />
        <details>
          <summary>{plural(d.frontier.size, "loose end")}</summary>
          {#each d.frontier.leaves as n (n.id)}
            <NodeLine {n} age="ago" branch />
          {/each}
        </details>
      </div>
    </section>

    <section class="section" id="dormant">
      <header><h2>Dormant</h2><span class="count">{d.dormant.length}</span><span class="aside">open, no new node for {d.stats.dormant_weeks}+ weeks</span></header>
      {#each d.dormant as n (n.id)}
        <NodeLine {n}>
          {#snippet extra()}<span>quiet for {n.weeks} weeks, since {fmtDate(n.last_activity)}</span>{/snippet}
        </NodeLine>
      {/each}
      {#if !d.dormant.length}<p class="empty">No open branch has gone quiet.</p>{/if}
    </section>

    <section class="section" id="theirs">
      <header><h2>Waiting on {d.them}</h2><span class="count">{d.awaiting_them.length + d.conclusions_awaiting_them.length}</span></header>
      {#each d.awaiting_them as n (n.id)}
        <NodeLine {n} age="waiting" branch />
      {/each}
      {#each d.conclusions_awaiting_them as n (n.id)}
        <NodeLine {n} age="ago">
          {#snippet extra()}<span class="ask">waiting for {d.them}'s agreement</span>{/snippet}
        </NodeLine>
      {/each}
      {#if !d.awaiting_them.length && !d.conclusions_awaiting_them.length}<p class="empty">Nothing is waiting on {d.them}.</p>{/if}
    </section>

    <section class="section" id="problems">
      <header><h2>Problems</h2><span class="count">{d.problems.length}</span>{#if d.problems.length}<span class="aside">{plural(errors.length, "error")}, {plural(warnings.length, "warning")}</span>{/if}</header>
      {#if d.problems.length}
        <ul class="problems">
          {#each d.problems as p, i (i)}
            <li class={p.severity}>
              <span class="sev">{p.severity}</span>
              <span class="where">
                {#if p.node_id}<a href="#/node/{p.node_id}" class="mono">{p.node_id}</a>{:else}<span class="mono">{p.path}</span>{/if}
                {#if p.title}<span class="t">{p.title}</span>{/if}
              </span>
              <span class="msg">{@html codeify(p.message)}</span>
            </li>
          {/each}
        </ul>
      {:else}
        <p class="empty">Every file parses and every link resolves.</p>
      {/if}
    </section>
  {/if}
</div>

<style>
  .hero {
    padding-top: 0.5rem;
  }
  .lede {
    font-family: var(--font-read);
    font-size: 1.55rem;
    line-height: 1.45;
    font-weight: 400;
    letter-spacing: -0.012em;
    margin: 0;
    font-variation-settings: "opsz" 36;
    text-wrap: pretty;
  }
  .lede a {
    text-decoration-thickness: 1px;
  }
  .who {
    color: var(--ink);
    font-family: var(--font-mono);
    font-size: 0.82em;
    font-weight: 600;
  }
  .ask {
    color: var(--text);
  }
  .ask em {
    font-style: normal;
    font-family: var(--font-read);
  }
  .group {
    margin: 1.1rem 0 0.4rem;
  }
  .group-title {
    margin: 0 0 0.1rem;
    font-size: 0.88rem;
    color: var(--muted);
  }
  .group-title a {
    color: var(--text);
    font-weight: 500;
  }
  .under {
    margin-left: 0.5rem;
    color: var(--faint);
  }
  .label {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    color: var(--faint);
  }
  .frontier {
    display: flex;
    flex-wrap: wrap;
    gap: 1rem 2rem;
    align-items: flex-start;
    padding-top: 0.6rem;
  }
  .frontier details {
    flex: 1 1 18rem;
  }
  details summary {
    cursor: pointer;
    color: var(--muted);
    font-size: 0.9rem;
  }
  .problems {
    list-style: none;
    padding: 0;
    margin: 0.4rem 0 0;
  }
  .problems li {
    display: grid;
    grid-template-columns: 4.6rem 1fr;
    gap: 0.1rem 0.6rem;
    padding: 0.45rem 0;
    border-bottom: 1px solid var(--rule);
    font-size: 0.9rem;
  }
  .sev {
    grid-row: span 2;
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-weight: 600;
    color: var(--warn);
  }
  li.error .sev {
    color: var(--danger);
  }
  .where .t {
    margin-left: 0.5rem;
    font-family: var(--font-read);
  }
  .msg {
    color: var(--muted);
  }
</style>
