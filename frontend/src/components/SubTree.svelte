<script lang="ts">
  import type { TreeNode } from "../lib/api";
  import { ink } from "../lib/ink.svelte";
  import SubTree from "./SubTree.svelte";

  let { node, focus, depth = 0 }: { node: TreeNode; focus: string; depth?: number } = $props();
  const quiet = $derived(node.eff_status === "parked" || node.eff_status === "resolved");
</script>

<li class="item {ink(node.author)}" class:unread={node.unread} class:quiet class:focus={node.id === focus} class:ref={node.ref}>
  <a class="card" href="#/node/{node.id}">
    <span class="title">{#if node.ref}↪ {/if}<span class="hl">{node.title}</span></span>
    <span class="meta">
      <span class="stamp">{node.author ?? "??"}</span>
      <span class="kind {node.kind ?? 'missing'}">{node.kind ?? "no kind"}</span>
      {#if node.status && node.status !== "open"}<span class="status {node.status}">{node.status}</span>{/if}
      {#if node.open_leaf}<span class="ring" title="loose end"></span>{/if}
      {#if node.ref}<span>synthesis, shown in full under its other parent</span>{/if}
      <span class="mono">{node.id}</span>
    </span>
    {#if node.summary && !node.ref}<span class="summary">{node.summary}</span>{/if}
  </a>
  {#if node.children_tree.length}
    <ul>
      {#each node.children_tree as c (c.id)}
        <SubTree node={c} {focus} depth={depth + 1} />
      {/each}
    </ul>
  {/if}
</li>

<style>
  .item {
    list-style: none;
    position: relative;
  }
  ul {
    margin: 0;
    padding-left: 1.4rem;
    border-left: 1px solid var(--rule);
    margin-left: 0.6rem;
  }
  .card {
    display: block;
    text-decoration: none;
    border-left: 3px solid var(--ink);
    padding: 0.35rem 0.7rem 0.4rem 0.75rem;
    margin: 0.3rem 0;
    border-radius: 0 var(--radius) var(--radius) 0;
  }
  .card:hover {
    background: var(--ink-wash);
  }
  .focus > .card {
    background: var(--sunken);
    box-shadow: inset 0 0 0 1px var(--rule-strong);
  }
  .quiet > .card {
    opacity: 0.55;
  }
  .ref > .card {
    border-left-style: dashed;
  }
  .ref .title {
    font-style: italic;
    color: var(--muted);
  }
  .title {
    display: block;
    font-family: var(--font-read);
    font-size: 1rem;
    line-height: 1.35;
  }
  .meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.5rem;
    align-items: center;
    font-size: 0.78rem;
    color: var(--muted);
    margin-top: 0.15rem;
  }
  .meta .mono {
    color: var(--faint);
  }
  .stamp {
    font-size: 0.66rem;
    height: 1.3em;
  }
  .ring {
    width: 0.6rem;
    height: 0.6rem;
    border-radius: 50%;
    border: 1.5px solid var(--ink);
  }
  .summary {
    display: block;
    font-family: var(--font-read);
    font-style: italic;
    font-size: 0.88rem;
    color: var(--muted);
    margin-top: 0.15rem;
  }
</style>
