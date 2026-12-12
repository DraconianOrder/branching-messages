// markdown-it with KaTeX maths ($…$, $$…$$) and [[id|title]] wikilinks.
// Raw HTML in node bodies is not rendered.

import MarkdownIt, { type StateInline, type StateBlock, type Env } from "markdown-it";
import katex from "katex";

function renderMath(src: string, display: boolean): string {
  return katex.renderToString(src, { displayMode: display, throwOnError: false, output: "html", strict: "ignore" });
}

function mathInline(state: StateInline, silent: boolean): boolean {
  const src = state.src;
  const start = state.pos;
  if (src[start] !== "$") return false;
  const display = src[start + 1] === "$";
  const open = display ? 2 : 1;
  const first = src[start + open];
  if (first === undefined || (!display && /\s/.test(first))) return false;
  let pos = start + open;
  while (pos < src.length) {
    const i = src.indexOf(display ? "$$" : "$", pos);
    if (i < 0) return false;
    if (src[i - 1] === "\\") {
      pos = i + 1;
      continue;
    }
    if (!display) {
      // "$5 and $6": a closing $ must not follow whitespace or precede a digit
      if (/\s/.test(src[i - 1]) || /\d/.test(src[i + 1] ?? "")) {
        pos = i + 1;
        continue;
      }
    }
    const content = src.slice(start + open, i);
    if (!content.trim()) return false;
    if (!silent) {
      const token = state.push(display ? "math_display_inline" : "math_inline", "math", 0);
      token.content = content;
      token.markup = display ? "$$" : "$";
    }
    state.pos = i + open;
    return true;
  }
  return false;
}

function mathBlock(state: StateBlock, startLine: number, endLine: number, silent: boolean): boolean {
  let pos = state.bMarks[startLine] + state.tShift[startLine];
  let max = state.eMarks[startLine];
  if (state.sCount[startLine] - state.blkIndent >= 4) return false;
  if (pos + 2 > max || state.src.slice(pos, pos + 2) !== "$$") return false;
  pos += 2;
  let firstLine = state.src.slice(pos, max);
  let lastLine = "";
  let next = startLine;
  let found = false;
  if (firstLine.trim().endsWith("$$")) {
    firstLine = firstLine.trim().slice(0, -2);
    found = true;
  }
  if (silent) return true;
  while (!found) {
    next++;
    if (next >= endLine) break;
    pos = state.bMarks[next] + state.tShift[next];
    max = state.eMarks[next];
    if (pos < max && state.tShift[next] < state.blkIndent) break;
    const line = state.src.slice(pos, max).trim();
    if (line.endsWith("$$")) {
      lastLine = line.slice(0, -2);
      found = true;
    }
  }
  if (!found) return false;
  state.line = next + 1;
  const token = state.push("math_block", "math", 0);
  token.block = true;
  token.content =
    (firstLine.trim() ? firstLine + "\n" : "") + state.getLines(startLine + 1, next, state.tShift[startLine], true) + (lastLine.trim() ? lastLine : "");
  token.map = [startLine, state.line];
  token.markup = "$$";
  return true;
}

const WIKILINK = /^\[\[([^\[\]|#]+?)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]/;

function wikilink(state: StateInline, silent: boolean): boolean {
  if (state.src.charCodeAt(state.pos) !== 0x5b /* [ */ || state.src.charCodeAt(state.pos + 1) !== 0x5b) return false;
  const m = WIKILINK.exec(state.src.slice(state.pos));
  if (!m) return false;
  if (!silent) {
    let target = m[1].trim().replace(/\\/g, "/");
    target = target.split("/").pop()!.replace(/\.md$/i, "");
    const token = state.push("wikilink", "a", 0);
    token.meta = { target, display: (m[2] ?? "").trim() || target };
  }
  state.pos += m[0].length;
  return true;
}

export interface RenderEnv {
  known?: Set<string>;
  titles?: Record<string, string>;
}

const md = MarkdownIt({ html: false, linkify: true, typographer: true });
md.inline.ruler.after("escape", "math_inline", mathInline);
md.inline.ruler.before("link", "wikilink", wikilink);
md.block.ruler.after("blockquote", "math_block", mathBlock, { alt: ["paragraph", "reference", "blockquote", "list"] });

md.renderer.rules.math_inline = (tokens, idx) => renderMath(tokens[idx].content, false);
md.renderer.rules.math_display_inline = (tokens, idx) => `<span class="math-display">${renderMath(tokens[idx].content, true)}</span>`;
md.renderer.rules.math_block = (tokens, idx) => `<div class="math-display">${renderMath(tokens[idx].content, true)}</div>\n`;
md.renderer.rules.wikilink = (tokens, idx, _opts, envAny) => {
  const env = (envAny ?? {}) as RenderEnv;
  const { target, display } = tokens[idx].meta as { target: string; display: string };
  const esc = md.utils.escapeHtml;
  const known = env.known;
  if (/^[a-z]{2}-\d{4,}$/.test(target)) {
    const broken = known && !known.has(target);
    const title = env.titles?.[target];
    const idOnly = display === target ? " id" : "";
    return `<a class="wikilink${broken ? " broken" : ""}${idOnly}" href="#/node/${esc(target)}"${title ? ` title="${esc(target + " · " + title)}"` : ""}>${esc(display)}</a>`;
  }
  return `<span class="wikilink other" title="${esc(target)}">${esc(display)}</span>`;
};

// external links open in a new tab
const defaultLinkOpen = md.renderer.rules.link_open ?? ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options));
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const href = String(tokens[idx].attrGet("href") ?? "");
  if (/^https?:/i.test(href)) {
    tokens[idx].attrSet("target", "_blank");
    tokens[idx].attrSet("rel", "noopener noreferrer");
  }
  return defaultLinkOpen(tokens, idx, options, env, self);
};

export function renderMarkdown(src: string, env: RenderEnv = {}): string {
  return md.render(src ?? "", env as Env);
}
