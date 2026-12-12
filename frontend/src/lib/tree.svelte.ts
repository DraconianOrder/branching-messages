// A shared copy of /api/tree, refetched when app.tick changes.

import { get, type TreePayload } from "./api";
import { app } from "./state.svelte";

export const treeStore = $state({
  tree: null as TreePayload | null,
  tick: -1,
  error: null as string | null,
});

let inflight: Promise<TreePayload> | null = null;
let inflightTick = -1;

export function loadTree(): Promise<TreePayload> {
  const tick = app.tick;
  if (treeStore.tree && treeStore.tick === tick) return Promise.resolve(treeStore.tree);
  if (inflight && inflightTick === tick) return inflight;
  inflightTick = tick;
  inflight = get<TreePayload>("/api/tree")
    .then((t) => {
      treeStore.tree = t;
      treeStore.tick = tick;
      treeStore.error = null;
      return t;
    })
    .catch((e) => {
      treeStore.error = e instanceof Error ? e.message : String(e);
      throw e;
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

let cachedFor: TreePayload | null = null;
let cachedIndex: { known: Set<string>; titles: Record<string, string> } | null = null;

/** Known ids and titles, for rendering wikilinks. Built once per tree. */
export function treeIndex(): { known: Set<string>; titles: Record<string, string> } | null {
  const t = treeStore.tree;
  if (!t) return null;
  if (cachedFor !== t) {
    const titles: Record<string, string> = {};
    for (const [id, n] of Object.entries(t.nodes)) titles[id] = n.title;
    cachedIndex = { known: new Set(Object.keys(t.nodes)), titles };
    cachedFor = t;
  }
  return cachedIndex;
}
