<script lang="ts">
  import type { NodePayload } from "../lib/api";

  let { node }: { node: NodePayload } = $props();
</script>

<div class="actions row-actions">
  <a class="btn" href="#/draft?reply={node.id}">Draft a reply</a>
  <a class="btn quiet" href="#/write?parent={node.id}">Write a reply by hand</a>
  <a class="btn quiet" href="#/branch/{node.id}">Open branch</a>
</div>

<style>
  .actions {
    margin-top: 1.8rem;
    padding-top: 1rem;
    border-top: 1px solid var(--rule);
  }
</style>
