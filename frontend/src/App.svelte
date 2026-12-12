<script lang="ts">
  import { app } from "./lib/state.svelte";
  import { ink } from "./lib/ink.svelte";
  import Home from "./views/Home.svelte";
  import Outline from "./views/Outline.svelte";
  import NodeView from "./views/NodeView.svelte";
  import Branch from "./views/Branch.svelte";
  import Graph from "./views/Graph.svelte";
  import Draft from "./views/Draft.svelte";
  import Write from "./views/Write.svelte";
  import Sync from "./views/Sync.svelte";
  import ConfirmDialog from "./components/ConfirmDialog.svelte";

  type Theme = "system" | "light" | "dark";
  let theme = $state<Theme>((localStorage.getItem("theme") as Theme) || "system");
  $effect(() => {
    if (theme === "system") {
      delete document.documentElement.dataset.theme;
      localStorage.removeItem("theme");
    } else {
      document.documentElement.dataset.theme = theme;
      localStorage.setItem("theme", theme);
    }
  });
  function cycleTheme() {
    theme = theme === "system" ? "light" : theme === "light" ? "dark" : "system";
  }

  const nav = [
    { name: "home", label: "Home", href: "#/" },
    { name: "outline", label: "Outline", href: "#/outline" },
    { name: "graph", label: "Graph", href: "#/graph" },
    { name: "draft", label: "Draft", href: "#/draft" },
    { name: "write", label: "Write a node", href: "#/write" },
    { name: "sync", label: "Sync", href: "#/sync" },
  ];
  const current = $derived(app.route.name === "node" || app.route.name === "branch" ? "outline" : app.route.name);
  const people = $derived(app.meta ? [app.meta.me, app.meta.them].sort() : []);
</script>

<header class="bar">
  <a class="brand" href="#/" aria-label="Home">
    <svg viewBox="0 0 32 32" width="20" height="20" aria-hidden="true">
      <path d="M9 4v10c0 5 4 6 7 8s7 3 7 8" fill="none" stroke="var(--ink-a)" stroke-width="3" stroke-linecap="round" />
      <path d="M23 4v10c0 5-4 6-7 8s-7 3-7 8" fill="none" stroke="var(--ink-b)" stroke-width="3" stroke-linecap="round" />
    </svg>
    {#if people.length}
      <span class="pair"><span class={ink(people[0])}>{people[0]}</span><span class="amp">&amp;</span><span class={ink(people[1])}>{people[1]}</span></span>
    {:else}
      <span class="pair">Conversation</span>
    {/if}
  </a>
  <nav aria-label="Main">
    {#each nav as item (item.name)}
      <a href={item.href} class:active={current === item.name} aria-current={current === item.name ? "page" : undefined}>{item.label}</a>
    {/each}
  </nav>
  <button class="theme btn quiet" onclick={cycleTheme} title="Theme: {theme}" aria-label="Theme: {theme}. Click to change.">
    {#if theme === "dark"}◐ Dark{:else if theme === "light"}◑ Light{:else}◒ Auto{/if}
  </button>
</header>

{#if app.metaError}
  <div class="banner error" role="alert">Can't reach the app server: {app.metaError}. Is <code>uv run convotree</code> still running?</div>
{:else if app.meta && !app.meta.repo_exists}
  <div class="banner error" role="alert">The conversation repo isn't at <code>{app.meta.repo_path}</code>. Check <code>repo_path</code> in config.toml.</div>
{/if}
{#if app.changedOnDisk}
  <div class="toast" role="status">Files changed on disk. Updated.</div>
{/if}

<main>
  {#if app.route.name === "home"}
    <Home />
  {:else if app.route.name === "outline"}
    <Outline focus={app.route.focus} />
  {:else if app.route.name === "node"}
    {#key app.route.id}<NodeView id={app.route.id} />{/key}
  {:else if app.route.name === "branch"}
    {#key app.route.id}<Branch id={app.route.id} />{/key}
  {:else if app.route.name === "graph"}
    <Graph id={app.route.id} />
  {:else if app.route.name === "draft"}
    <Draft reply={app.route.reply} file={app.route.file} />
  {:else if app.route.name === "write"}
    <Write parent={app.route.parent} />
  {:else if app.route.name === "sync"}
    <Sync />
  {:else}
    <div class="page"><p class="empty">Nothing at <code>#{app.route.path}</code>. <a href="#/">Go home</a>.</p></div>
  {/if}
</main>

<ConfirmDialog />

<style>
  .bar {
    position: sticky;
    top: 0;
    z-index: 20;
    display: flex;
    align-items: center;
    gap: 1.5rem;
    padding: 0.55rem 1.5rem;
    background: color-mix(in srgb, var(--paper) 88%, transparent);
    backdrop-filter: blur(8px);
    border-bottom: 1px solid var(--rule);
  }
  .brand {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    text-decoration: none;
  }
  .pair {
    font-family: var(--font-mono);
    font-size: 0.85rem;
    font-weight: 600;
  }
  .pair .ink-a,
  .pair .ink-b {
    color: var(--ink);
  }
  .amp {
    color: var(--faint);
    margin: 0 0.25em;
    font-weight: 400;
  }
  nav {
    display: flex;
    gap: 0.25rem;
    flex-wrap: wrap;
  }
  nav a {
    text-decoration: none;
    color: var(--muted);
    font-size: 0.9rem;
    padding: 0.25rem 0.6rem;
    border-radius: var(--radius);
  }
  nav a:hover {
    color: var(--text);
    background: var(--sunken);
  }
  nav a.active {
    color: var(--text);
    box-shadow: inset 0 -2px 0 var(--text);
    border-radius: 0;
  }
  .theme {
    margin-left: auto;
    font-size: 0.82rem;
  }
  .banner {
    padding: 0.6rem 1.5rem;
    font-size: 0.9rem;
    background: var(--danger-wash);
    border-bottom: 1px solid var(--danger);
  }
  .toast {
    position: fixed;
    bottom: 1.2rem;
    right: 1.2rem;
    z-index: 30;
    background: var(--text);
    color: var(--paper);
    padding: 0.5rem 0.9rem;
    border-radius: var(--radius);
    font-size: 0.85rem;
    box-shadow: var(--shadow);
  }
</style>
