<script lang="ts">
  import Markdown from "./Markdown.svelte";

  interface Props {
    value: string;
    id: string;
    label: string;
    placeholder?: string;
    rows?: number;
    onsave?: () => void;
  }
  let { value = $bindable(""), id, label, placeholder = "", rows = 16, onsave }: Props = $props();

  function onKey(e: KeyboardEvent) {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s" && onsave) {
      e.preventDefault();
      onsave();
    }
  }
</script>

<div class="editor">
  <div class="pane">
    <label class="eyebrow" for={id}>{label}</label>
    <textarea {id} bind:value {placeholder} {rows} spellcheck="true" onkeydown={onKey}></textarea>
    <p class="tip">Markdown, with <code>$…$</code> and <code>$$…$$</code> for maths and <code>[[id|title]]</code> for links.</p>
  </div>
  <div class="pane">
    <p class="eyebrow">Preview</p>
    <div class="preview">
      {#if value.trim()}<Markdown src={value} />{:else}<p class="empty">The preview appears here as you type.</p>{/if}
    </div>
  </div>
</div>

<style>
  .editor {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 1.4rem;
  }
  @media (max-width: 860px) {
    .editor {
      grid-template-columns: 1fr;
    }
  }
  .pane {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }
  textarea {
    flex: 1;
    width: 100%;
    resize: vertical;
    min-height: 16rem;
    padding: 0.8rem 0.9rem;
    border: 1px solid var(--rule-strong);
    border-radius: var(--radius);
    background: var(--surface);
    font-family: var(--font-mono);
    font-size: 0.9rem;
    line-height: 1.6;
  }
  .tip {
    font-size: 0.78rem;
    color: var(--faint);
    margin: 0.4rem 0 0;
  }
  .preview {
    flex: 1;
    border: 1px dashed var(--rule-strong);
    border-radius: var(--radius);
    padding: 0.8rem 1rem;
    min-height: 16rem;
    overflow: auto;
  }
  .preview :global(.prose) {
    font-size: 1rem;
  }
</style>
