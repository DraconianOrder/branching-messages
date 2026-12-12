<script lang="ts">
  import { propose } from "../lib/dialog.svelte";
  import { plural } from "../lib/format";

  let { count, rounds }: { count: number; rounds: string[] } = $props();
</script>

<div class="markseen">
  <button class="btn" onclick={() => propose("/api/actions/mark-seen/preview", undefined, { confirmLabel: "Mark as seen" })}>
    Mark all as seen
  </button>
  <span class="hint">
    {#if count}Records {plural(rounds.length, "round")} as seen in your state file and adds a catch-up line to the log.{:else}Updates your last-caught-up date.{/if}
  </span>
</div>

<style>
  .markseen {
    display: flex;
    gap: 0.9rem;
    align-items: center;
    flex-wrap: wrap;
    margin-top: 1rem;
  }
  .hint {
    font-size: 0.82rem;
    color: var(--faint);
  }
</style>
