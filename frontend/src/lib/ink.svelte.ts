import { app } from "./state.svelte";

// Inks belong to people, not to "me" and "them": the alphabetically first
// initials write in ink A, the other in ink B, on both laptops.
export function ink(author: string | null | undefined): string {
  const m = app.meta;
  if (!author || !m) return "ink-none";
  const [a, b] = [m.me, m.them].sort();
  if (author === a) return "ink-a";
  if (author === b) return "ink-b";
  return "ink-none";
}

export function isMe(author: string | null | undefined): boolean {
  return !!author && author === app.meta?.me;
}
