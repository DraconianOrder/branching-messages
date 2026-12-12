<script lang="ts">
  let { count, rounds }: { count: number; rounds: string[] } = $props();
</script>

<span hidden>{count}{rounds.length}</span>
