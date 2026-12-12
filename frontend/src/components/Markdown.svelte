<script lang="ts">
  import { renderMarkdown } from "../lib/markdown";
  import { loadTree, treeIndex } from "../lib/tree.svelte";

  let { src, class: cls = "" }: { src: string; class?: string } = $props();

  $effect(() => {
    loadTree().catch(() => {});
  });

  const html = $derived.by(() => {
    const idx = treeIndex();
    return renderMarkdown(src, idx ? { known: idx.known, titles: idx.titles } : {});
  });
</script>

<div class="prose {cls}">{@html html}</div>
