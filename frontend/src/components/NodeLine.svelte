<script lang="ts">
  import type { Brief } from "../lib/api";
  import { ink } from "../lib/ink.svelte";
  import { ago, statusLabel } from "../lib/format";
  import type { Snippet } from "svelte";

  interface Props {
    n: Brief;
    age?: "ago" | "waiting" | false;
    branch?: boolean;
    summary?: boolean;
    extra?: Snippet;
  }
  let { n, age = false, branch = false, summary = false, extra }: Props = $props();
  const status = $derived(statusLabel(n));
  const quiet = $derived(n.eff_status === "parked" || n.eff_status === "resolved");
</script>

<a class="nodeline {ink(n.author)}" class:unread={n.unread} class:quiet href={`#/node/${n.id}`}>
  <span class="title"><span class="hl">{n.title}</span></span>
  <span class="meta-line">
    <span class="stamp" title={n.author ?? "no author"}>{n.author ?? "??"}</span>
    <span class="kind {n.kind ?? 'missing'}">{n.kind ?? "no kind"}</span>
    <span class="mono">{n.id}</span>
    {#if age && n.age_weeks != null}
      <span>{age === "waiting" ? `waiting ${ago(n.age_weeks)}` : n.age_weeks === 0 ? "this week" : `${ago(n.age_weeks)} ago`}</span>
    {/if}
    {#if branch && n.branch_title && n.branch_title !== n.title}
      <span class="branch">in <em>{n.branch_title}</em></span>
    {/if}
    {#if status}<span class="status {n.status ?? n.eff_status}">{status}</span>{/if}
    {#if n.open_leaf}<span class="leaf" title="Open leaf: the conversation continues here">loose end</span>{/if}
    {#if n.unread}<span class="sr-only">(new)</span>{/if}
    {#if n.problem}<span class="flag {n.problem}">{n.problem === "error" ? "problem" : "warning"}</span>{/if}
    {#if extra}{@render extra()}{/if}
  </span>
  {#if summary && n.summary}<span class="summary">{n.summary}</span>{/if}
</a>

<style>
  .nodeline {
    display: block;
    text-decoration: none;
    border-left: 3px solid var(--ink);
    padding: 0.45rem 0.7rem 0.5rem 0.85rem;
    margin: 0.35rem 0;
    border-radius: 0 var(--radius) var(--radius) 0;
    transition: background-color 120ms;
  }
  .nodeline:hover {
    background: var(--ink-wash);
  }
  .nodeline.quiet {
    opacity: 0.6;
  }
  .title {
    display: block;
    font-family: var(--font-read);
    font-size: 1.04rem;
    font-weight: 500;
    line-height: 1.35;
    margin-bottom: 0.15rem;
  }
  .summary {
    display: block;
    margin-top: 0.2rem;
    font-family: var(--font-read);
    font-size: 0.92rem;
    color: var(--muted);
    font-style: italic;
  }
  .branch em {
    font-style: normal;
    color: var(--text);
  }
  .leaf {
    display: inline-flex;
    align-items: center;
    gap: 0.3em;
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-size: 0.85rem;
    color: var(--ink);
  }
  .leaf::before {
    content: "";
    width: 0.55em;
    height: 0.55em;
    border-radius: 50%;
    border: 1.5px solid var(--ink);
  }
  .flag {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-size: 0.85rem;
    color: var(--warn);
  }
  .flag.error {
    color: var(--danger);
  }
</style>
