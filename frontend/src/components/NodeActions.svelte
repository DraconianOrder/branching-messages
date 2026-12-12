<script lang="ts">
  import type { NodePayload } from "../lib/api";
  import { propose } from "../lib/dialog.svelte";

  let { node }: { node: NodePayload } = $props();
</script>

<div class="actions row-actions">
  {#if node.actions.agree}
    <button class="btn primary" onclick={() => propose("/api/actions/agree/preview", { id: node.id }, { confirmLabel: "Agree and write" })}>Agree to this conclusion</button>
  {/if}
  <a class="btn" href="#/draft?reply={node.id}">Draft a reply</a>
  <a class="btn quiet" href="#/write?parent={node.id}">Write a reply by hand</a>
  <a class="btn quiet" href="#/branch/{node.id}">Open branch</a>
  <span class="spacer"></span>
  {#if node.actions.park}
    <button class="btn quiet" onclick={() => propose("/api/actions/park/preview", { id: node.id }, { confirmLabel: "Park it" })} title="Set this node and everything below it aside">Park</button>
  {/if}
  {#if node.actions.unpark}
    <button class="btn" onclick={() => propose("/api/actions/unpark/preview", { id: node.id }, { confirmLabel: "Unpark it" })}>Unpark</button>
  {/if}
</div>

<style>
  .actions {
    margin-top: 1.8rem;
    padding-top: 1rem;
    border-top: 1px solid var(--rule);
  }
  .spacer {
    flex: 1;
  }
</style>
