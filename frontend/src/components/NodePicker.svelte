<script lang="ts">
  import { loadTree, treeStore } from "../lib/tree.svelte";
  import { ink } from "../lib/ink.svelte";
  import type { Brief } from "../lib/api";

  interface Props {
    value: string[];
    max?: number;
    label: string;
    placeholder?: string;
    exclude?: string[];
    id: string;
  }
  let { value = $bindable([]), max = 1, label, placeholder = "Search by title or id", exclude = [], id }: Props = $props();

  let query = $state("");
  let active = $state(0);
  let open = $state(false);

  $effect(() => {
    loadTree().catch(() => {});
  });

  const results = $derived.by((): Brief[] => {
    const t = treeStore.tree;
    if (!t || !query.trim()) return [];
    const words = query.toLowerCase().split(/\s+/).filter(Boolean);
    const skip = new Set([...value, ...exclude]);
    const scored: [number, Brief][] = [];
    for (const n of Object.values(t.nodes)) {
      if (skip.has(n.id)) continue;
      const hay = `${n.id} ${n.title} ${n.summary ?? ""}`.toLowerCase();
      if (!words.every((w) => hay.includes(w))) continue;
      let score = 0;
      if (n.id === query.trim().toLowerCase()) score += 100;
      if (n.title.toLowerCase().startsWith(words[0])) score += 10;
      if (n.open_leaf) score += 5;
      if (n.eff_status === "open") score += 2;
      scored.push([score, n]);
    }
    scored.sort((a, b) => b[0] - a[0] || (b[1].created ?? "").localeCompare(a[1].created ?? ""));
    return scored.slice(0, 8).map(([, n]) => n);
  });

  function pick(n: Brief) {
    if (value.length >= max) value = [...value.slice(0, max - 1), n.id];
    else value = [...value, n.id];
    query = "";
    active = 0;
    open = false;
  }

  function remove(nid: string) {
    value = value.filter((v) => v !== nid);
  }

  function onKey(e: KeyboardEvent) {
    if (e.key === "ArrowDown") {
      active = Math.min(results.length - 1, active + 1);
      open = true;
      e.preventDefault();
    } else if (e.key === "ArrowUp") {
      active = Math.max(0, active - 1);
      e.preventDefault();
    } else if (e.key === "Enter" && open && results[active]) {
      pick(results[active]);
      e.preventDefault();
    } else if (e.key === "Escape") {
      open = false;
    }
  }
</script>

<div class="picker">
  <label for={id} class="lab">{label}</label>
  {#if value.length}
    <ul class="chips">
      {#each value as v (v)}
        {@const n = treeStore.tree?.nodes[v]}
        <li class={ink(n?.author)}>
          <span class="stamp">{n?.author ?? "??"}</span>
          <span class="t">{n?.title ?? v}</span>
          <span class="mono">{v}</span>
          <button type="button" class="x" aria-label="Remove {n?.title ?? v}" onclick={() => remove(v)}>×</button>
        </li>
      {/each}
    </ul>
  {/if}
  {#if value.length < max}
    <div class="combo">
      <input
        {id}
        type="text"
        role="combobox"
        aria-expanded={open && results.length > 0}
        aria-controls="{id}-list"
        aria-autocomplete="list"
        autocomplete="off"
        {placeholder}
        bind:value={query}
        oninput={() => {
          open = true;
          active = 0;
        }}
        onkeydown={onKey}
        onblur={() => setTimeout(() => (open = false), 150)}
      />
      {#if open && results.length}
        <ul class="results" id="{id}-list" role="listbox">
          {#each results as n, i (n.id)}
            <li
              role="option"
              aria-selected={i === active}
              class="{ink(n.author)}"
              class:active={i === active}
              onmousedown={(e) => {
                e.preventDefault();
                pick(n);
              }}
            >
              <span class="t">{n.title}</span>
              <span class="meta"><span class="mono">{n.id}</span> {n.kind ?? "no kind"}{n.eff_status !== "open" ? ` · ${n.eff_status}` : ""}{n.open_leaf ? " · loose end" : ""}</span>
            </li>
          {/each}
        </ul>
      {/if}
    </div>
  {/if}
</div>

<style>
  .picker {
    display: grid;
    gap: 0.35rem;
  }
  .lab {
    font-size: 0.85rem;
    font-weight: 500;
  }
  .chips {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: 0.3rem;
  }
  .chips li {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    border-left: 3px solid var(--ink);
    background: var(--ink-wash);
    padding: 0.3rem 0.4rem 0.3rem 0.6rem;
    border-radius: 0 var(--radius) var(--radius) 0;
  }
  .chips .t {
    font-family: var(--font-read);
    flex: 1;
  }
  .chips .mono {
    color: var(--faint);
    font-size: 0.75rem;
  }
  .x {
    border: 0;
    background: none;
    cursor: pointer;
    color: var(--muted);
    font-size: 1.1rem;
    line-height: 1;
    padding: 0 0.3rem;
  }
  .combo {
    position: relative;
  }
  input {
    width: 100%;
    padding: 0.45rem 0.6rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    background: var(--surface);
  }
  .results {
    position: absolute;
    z-index: 10;
    left: 0;
    right: 0;
    top: calc(100% + 4px);
    list-style: none;
    margin: 0;
    padding: 0.25rem;
    background: var(--surface);
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    box-shadow: var(--shadow);
    max-height: 20rem;
    overflow: auto;
  }
  .results li {
    padding: 0.35rem 0.55rem;
    border-left: 3px solid var(--ink);
    border-radius: 0 4px 4px 0;
    cursor: pointer;
    display: grid;
  }
  .results li.active {
    background: var(--sunken);
  }
  .results .t {
    font-family: var(--font-read);
  }
  .results .meta {
    font-size: 0.75rem;
    color: var(--muted);
  }
</style>
