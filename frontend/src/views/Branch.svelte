<script lang="ts">
  let { ...rest }: Record<string, unknown> = $props();
</script>

<div class="page"><p class="empty">Branch is coming in a later phase. {Object.keys(rest).length ? "" : ""}</p></div>
