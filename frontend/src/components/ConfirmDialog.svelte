<script lang="ts">
  import { dialog, confirm, close, retry } from "../lib/dialog.svelte";

  let el = $state<HTMLDialogElement | null>(null);

  $effect(() => {
    if (!el) return;
    if (dialog.open && !el.open) el.showModal();
    if (!dialog.open && el.open) el.close();
  });

  const OP: Record<string, string> = { create: "new file", modify: "edit", append: "append", delete: "delete" };

  function lineClass(line: string): string {
    if (line.startsWith("+++") || line.startsWith("---")) return "file";
    if (line.startsWith("@@")) return "hunk";
    if (line.startsWith("+")) return "add";
    if (line.startsWith("-")) return "del";
    return "";
  }
</script>

<dialog bind:this={el} onclose={close} aria-labelledby="plan-title">
  <div class="box">
    {#if dialog.busy && !dialog.plan}
      <p class="empty">Preparing…</p>
    {:else if dialog.plan}
      {@const p = dialog.plan}
      <p class="eyebrow">Check before writing</p>
      <h2 id="plan-title">{p.title}</h2>
      {#if p.warnings.length}
        <div class="notice warn">
          {#each p.warnings as w, i (i)}<p>{w}</p>{/each}
        </div>
      {/if}
      <p class="lead">The app will change exactly {p.changes.length === 1 ? "this file" : `these ${p.changes.length} files`} in the conversation repo:</p>
      <ul class="files">
        {#each p.changes as c (c.path)}
          <li>
            <div class="file-head">
              <span class="op {c.op}">{OP[c.op] ?? c.op}</span>
              <span class="mono path">{c.path}</span>
            </div>
            {#if c.summary.length}
              <ul class="summary">
                {#each c.summary as s, i (i)}<li class="mono">{s}</li>{/each}
              </ul>
            {/if}
            {#if c.diff}
              <details>
                <summary>Show the diff</summary>
                <pre class="diff">{#each c.diff.split("\n") as line, i (i)}<span class={lineClass(line)}>{line}</span>
{/each}</pre>
              </details>
            {/if}
          </li>
        {/each}
      </ul>
    {/if}

    {#if dialog.error}
      <div class="notice error" role="alert">
        <p>{dialog.error}</p>
      </div>
    {/if}

    <div class="buttons">
      {#if dialog.conflict}
        <button class="btn primary" onclick={retry} disabled={dialog.busy}>Prepare again</button>
      {:else if dialog.plan}
        <button class="btn primary" onclick={confirm} disabled={dialog.busy}>{dialog.busy ? "Writing…" : dialog.confirmLabel}</button>
      {/if}
      <button class="btn quiet" onclick={close}>{dialog.plan || dialog.busy ? "Cancel" : "Close"}</button>
    </div>
  </div>
</dialog>

<style>
  dialog {
    border: 1px solid var(--rule-strong);
    border-radius: 10px;
    background: var(--surface);
    color: var(--text);
    padding: 0;
    width: min(44rem, calc(100vw - 2rem));
    max-height: calc(100vh - 3rem);
    box-shadow: var(--shadow);
  }
  dialog::backdrop {
    background: rgba(10, 14, 12, 0.35);
    backdrop-filter: blur(2px);
  }
  .box {
    padding: 1.3rem 1.5rem 1.2rem;
  }
  h2 {
    font-size: 1.35rem;
    margin: 0 0 0.9rem;
  }
  .lead {
    font-size: 0.9rem;
    color: var(--muted);
    margin: 0.8rem 0 0.5rem;
  }
  .notice p {
    margin: 0.15rem 0;
  }
  .files {
    list-style: none;
    padding: 0;
    margin: 0;
    border-top: 1px solid var(--rule);
  }
  .files > li {
    padding: 0.6rem 0;
    border-bottom: 1px solid var(--rule);
  }
  .file-head {
    display: flex;
    gap: 0.6rem;
    align-items: baseline;
  }
  .op {
    font-variant: all-small-caps;
    letter-spacing: 0.05em;
    font-weight: 600;
    min-width: 4.5rem;
    color: var(--muted);
  }
  .op.create {
    color: var(--ink-b);
  }
  .op.delete {
    color: var(--danger);
  }
  .path {
    word-break: break-all;
  }
  .summary {
    margin: 0.3rem 0 0 5.1rem;
    padding: 0;
    list-style: none;
    font-size: 0.82rem;
    color: var(--muted);
  }
  details {
    margin: 0.35rem 0 0 5.1rem;
  }
  details summary {
    cursor: pointer;
    font-size: 0.82rem;
    color: var(--muted);
  }
  .diff {
    margin: 0.4rem 0 0;
    padding: 0.6rem 0.8rem;
    background: var(--sunken);
    border-radius: var(--radius);
    font-family: var(--font-mono);
    font-size: 0.76rem;
    line-height: 1.5;
    overflow-x: auto;
    max-height: 18rem;
  }
  .diff .add {
    color: var(--ink-b);
  }
  .diff .del {
    color: var(--danger);
  }
  .diff .hunk,
  .diff .file {
    color: var(--faint);
  }
  .buttons {
    display: flex;
    gap: 0.6rem;
    justify-content: flex-end;
    margin-top: 1.1rem;
  }
</style>
