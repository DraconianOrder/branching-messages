// The confirm dialog: every write is previewed as a plan of exact file
// changes, shown here, and only applied when the user confirms.

import { send, ApiError, type Plan } from "./api";
import { noteWrite } from "./state.svelte";

interface Pending {
  path: string;
  body?: unknown;
  confirmLabel: string;
  onDone?: (result: Record<string, unknown>) => void;
}

export const dialog = $state({
  open: false,
  plan: null as Plan | null,
  busy: false,
  error: null as string | null,
  conflict: false,
  confirmLabel: "Write these changes",
});

let pending: Pending | null = null;

export async function propose(path: string, body?: unknown, opts: { confirmLabel?: string; onDone?: (r: Record<string, unknown>) => void } = {}) {
  pending = { path, body, confirmLabel: opts.confirmLabel ?? "Write these changes", onDone: opts.onDone };
  dialog.open = true;
  dialog.busy = true;
  dialog.error = null;
  dialog.conflict = false;
  dialog.plan = null;
  dialog.confirmLabel = pending.confirmLabel;
  try {
    dialog.plan = await send<Plan>("POST", path, body);
  } catch (e) {
    dialog.error = e instanceof Error ? e.message : String(e);
  } finally {
    dialog.busy = false;
  }
}

export async function retry() {
  if (pending) await propose(pending.path, pending.body, { confirmLabel: pending.confirmLabel, onDone: pending.onDone });
}

export async function confirm() {
  const plan = dialog.plan;
  if (!plan) return;
  dialog.busy = true;
  dialog.error = null;
  try {
    const r = await send<{ ok: boolean; result: Record<string, unknown> }>("POST", `/api/plans/${plan.token}/apply`);
    const done = pending?.onDone;
    close();
    noteWrite();
    done?.(r.result);
  } catch (e) {
    dialog.error = e instanceof Error ? e.message : String(e);
    dialog.conflict = e instanceof ApiError && (e.status === 409 || e.status === 410);
  } finally {
    dialog.busy = false;
  }
}

export function close() {
  dialog.open = false;
  dialog.plan = null;
  dialog.error = null;
  dialog.conflict = false;
  pending = null;
}
