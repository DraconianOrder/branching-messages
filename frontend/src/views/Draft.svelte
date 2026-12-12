<script lang="ts">
  import { get, send } from "../lib/api";
  import { app, go } from "../lib/state.svelte";
  import { loadTree } from "../lib/tree.svelte";
  import { propose } from "../lib/dialog.svelte";
  import MarkdownEditor from "../components/MarkdownEditor.svelte";
  import NodePicker from "../components/NodePicker.svelte";

  let { reply, file }: { reply?: string; file?: string } = $props();

  interface DraftItem {
    name: string;
    created: string;
    status: string;
    preview: string;
    words: number;
  }

  let text = $state("");
  let title = $state("");
  let current = $state<string | null>(null); // file name when editing a saved draft
  let savedText = $state("");
  let message = $state<string | null>(null);
  let error = $state<string | null>(null);
  let busy = $state(false);
  let drafts = $state<DraftItem[]>([]);
  let inboxDir = $state("inbox/");
  let replyPick = $state<string[]>([]);

  const dirty = $derived(text !== savedText);

  async function loadList() {
    try {
      const r = await get<{ dir: string; drafts: DraftItem[] }>("/api/drafts");
      drafts = r.drafts;
      inboxDir = r.dir;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }

  $effect(() => {
    void app.tick;
    void loadList();
  });

  // open a saved draft, or start one replying to a node
  $effect(() => {
    if (file) {
      void openDraft(file);
    } else if (reply) {
      void loadTree().then((t) => {
        const n = t.nodes[reply];
        if (n && !text.trim()) {
          text = `Replying to: [[${n.id}|${n.title}]]\n\n`;
          savedText = "";
        }
      });
    }
  });

  // add "Replying to" lines from the picker
  $effect(() => {
    if (!replyPick.length) return;
    const id = replyPick[0];
    void loadTree().then((t) => {
      const n = t.nodes[id];
      if (n) text = `Replying to: [[${n.id}|${n.title}]]\n` + (text.startsWith("Replying to:") ? text : `\n${text}`);
      replyPick = [];
    });
  });

  async function openDraft(name: string) {
    try {
      const d = await get<{ name: string; text: string }>(`/api/drafts/${encodeURIComponent(name)}`);
      text = d.text;
      savedText = d.text;
      current = d.name;
      message = null;
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    }
  }

  async function save() {
    if (!text.trim()) {
      error = "The draft is empty.";
      return;
    }
    busy = true;
    error = null;
    try {
      if (current) {
        await send("PUT", `/api/drafts/${encodeURIComponent(current)}`, { text });
        message = `Saved ${inboxDir}/${current}.`;
      } else {
        const r = await send<{ result: { name: string } }>("POST", "/api/drafts", { text, title });
        current = r.result.name;
        message = `Saved to ${inboxDir}/${current}. Claude files it into nodes when you run tree-reply.`;
        history.replaceState(null, "", `#/draft?file=${encodeURIComponent(current)}`);
      }
      savedText = text;
      await loadList();
    } catch (e) {
      error = e instanceof Error ? e.message : String(e);
    } finally {
      busy = false;
    }
  }

  function startNew() {
    if (dirty && !confirm("Discard the unsaved changes to this draft?")) return;
    text = "";
    savedText = "";
    title = "";
    current = null;
    message = null;
    go("/draft");
  }

  function remove(name: string) {
    propose(`/api/drafts/${encodeURIComponent(name)}/delete/preview`, undefined, {
      confirmLabel: "Delete the draft",
      onDone: () => {
        if (current === name) {
          text = "";
          savedText = "";
          current = null;
          go("/draft");
        }
        void loadList();
      },
    });
  }

  $effect(() => {
    const warn = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  });
</script>

<div class="page wide">
  <header class="head">
    <p class="eyebrow">Draft box</p>
    <h1>{current ? "Edit draft" : "Write a draft"}</h1>
    <p class="intro">Write freely, as many points as you like. Drafts are saved to <code>{inboxDir}/</code> on this laptop and are never committed. Claude splits them into nodes later with <em>tree-reply</em>.</p>
  </header>

  <div class="form">
    <div class="row">
      {#if !current}
        <label class="field">
          <span>Short title for the file name <span class="opt">optional</span></span>
          <input type="text" bind:value={title} placeholder="e.g. Re time's arrow" maxlength="80" />
        </label>
      {:else}
        <p class="field file"><span>File</span> <code>{inboxDir}/{current}</code></p>
      {/if}
      <div class="field">
        <NodePicker id="reply-pick" label="Add a “Replying to” line" bind:value={replyPick} placeholder="Find the node you're answering" />
      </div>
    </div>

    <MarkdownEditor id="draft-text" label="Draft" bind:value={text} onsave={save} placeholder="Say what you think. Separate points with blank lines or headings; Claude will split them." />

    <div class="bar">
      <button class="btn primary" onclick={save} disabled={busy || !text.trim() || (!!current && !dirty)}>
        {busy ? "Saving…" : current ? "Save changes" : "Save to inbox"}
      </button>
      {#if current}<button class="btn quiet" onclick={startNew}>Start a new draft</button>{/if}
      <span class="savestate">
        {#if error}<span class="err">{error}</span>{:else if dirty}Unsaved changes · <kbd>Ctrl</kbd> <kbd>S</kbd> saves{:else if message}{message}{/if}
      </span>
    </div>
  </div>

  <section class="section">
    <header><h2>Pending drafts</h2><span class="count">{drafts.length}</span><span class="aside">waiting for Claude to file them</span></header>
    {#if drafts.length}
      <ul class="drafts">
        {#each drafts as d (d.name)}
          <li class:current={d.name === current}>
            <div class="d-main">
              <a href="#/draft?file={encodeURIComponent(d.name)}" class="d-name">{d.name.replace(/\.md$/, "")}</a>
              <span class="d-meta">{d.words} words · {d.status || "no status"}</span>
              <span class="d-preview">{d.preview}</span>
            </div>
            <div class="row-actions">
              <a class="btn quiet" href="#/draft?file={encodeURIComponent(d.name)}">Edit</a>
              <button class="btn quiet" onclick={() => remove(d.name)}>Delete</button>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="empty">No pending drafts.</p>
    {/if}
  </section>
</div>

<style>
  .head h1 {
    font-size: 1.8rem;
    margin: 0 0 0.4rem;
  }
  .intro {
    color: var(--muted);
    max-width: 46rem;
    margin: 0 0 1.4rem;
  }
  .form {
    display: grid;
    gap: 1rem;
  }
  .row {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.4rem;
    align-items: start;
  }
  @media (max-width: 860px) {
    .row {
      grid-template-columns: 1fr;
    }
  }
  .field {
    display: grid;
    gap: 0.35rem;
    font-size: 0.85rem;
    font-weight: 500;
    margin: 0;
  }
  .field.file {
    display: block;
    font-weight: 400;
    color: var(--muted);
  }
  .opt {
    font-weight: 400;
    color: var(--faint);
  }
  .field input {
    padding: 0.45rem 0.6rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    background: var(--surface);
    font-weight: 400;
  }
  .bar {
    display: flex;
    gap: 0.8rem;
    align-items: center;
    flex-wrap: wrap;
  }
  .savestate {
    font-size: 0.85rem;
    color: var(--muted);
  }
  .err {
    color: var(--danger);
  }
  .drafts {
    list-style: none;
    padding: 0;
    margin: 0;
  }
  .drafts li {
    display: flex;
    gap: 1rem;
    align-items: flex-start;
    justify-content: space-between;
    padding: 0.7rem 0;
    border-bottom: 1px solid var(--rule);
  }
  .drafts li.current {
    background: var(--hl-soft);
    margin: 0 -0.6rem;
    padding: 0.7rem 0.6rem;
  }
  .d-main {
    display: grid;
    gap: 0.15rem;
    min-width: 0;
  }
  .d-name {
    font-family: var(--font-mono);
    font-size: 0.85rem;
  }
  .d-meta {
    font-size: 0.78rem;
    color: var(--faint);
  }
  .d-preview {
    font-family: var(--font-read);
    color: var(--muted);
    font-size: 0.92rem;
    overflow: hidden;
    text-overflow: ellipsis;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
  }
</style>
