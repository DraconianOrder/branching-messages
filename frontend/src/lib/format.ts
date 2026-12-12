import type { Brief } from "./api";

export function ago(weeks: number | null | undefined): string {
  if (weeks === null || weeks === undefined) return "";
  if (weeks === 0) return "this week";
  if (weeks === 1) return "1 week";
  return `${weeks} weeks`;
}

export function fmtDate(d: string | null | undefined): string {
  if (!d) return "—";
  const [y, m, day] = d.split("-").map(Number);
  if (!y || !m || !day) return d;
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  return `${day} ${months[m - 1]} ${y}`;
}

export function inkClass(author: string | null | undefined, me: string | undefined): string {
  if (!author) return "ink-none";
  return author === me ? "ink-me" : "ink-them";
}

export function plural(n: number, one: string, many = one + "s"): string {
  return `${n} ${n === 1 ? one : many}`;
}

export function statusLabel(b: Brief): string | null {
  if (b.status && b.status !== "open") return b.status;
  if (b.eff_status !== "open") return `in ${b.eff_status} branch`;
  return null;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function shortDate(d: string | null | undefined): string {
  if (!d) return "";
  const [, m, day] = d.split("-").map(Number);
  return m && day ? `${day} ${MONTHS[m - 1]}` : d;
}

function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

/** Escape a plain message and show `backticked` parts as code. */
export function codeify(msg: string): string {
  return escapeHtml(msg).replace(/`([^`]+)`/g, "<code>$1</code>");
}
