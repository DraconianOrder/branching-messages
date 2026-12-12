// App-wide state: the current route, the meta info, and a refresh counter
// that views watch so they refetch when the repo changes on disk.

import { get, type Meta } from "./api";

export type Route =
  | { name: "home" }
  | { name: "outline"; focus?: string }
  | { name: "node"; id: string }
  | { name: "branch"; id: string }
  | { name: "graph"; id?: string }
  | { name: "draft"; reply?: string; file?: string }
  | { name: "write"; parent?: string }
  | { name: "sync" }
  | { name: "notfound"; path: string };

function parse(hash: string): Route {
  const raw = hash.replace(/^#\/?/, "");
  const [pathPart, query = ""] = raw.split("?");
  const parts = pathPart.split("/").filter(Boolean).map(decodeURIComponent);
  const q = new URLSearchParams(query);
  switch (parts[0] ?? "") {
    case "":
      return { name: "home" };
    case "outline":
      return { name: "outline", focus: q.get("focus") ?? undefined };
    case "node":
      return parts[1] ? { name: "node", id: parts[1] } : { name: "home" };
    case "branch":
      return parts[1] ? { name: "branch", id: parts[1] } : { name: "home" };
    case "graph":
      return { name: "graph", id: parts[1] };
    case "draft":
      return { name: "draft", reply: q.get("reply") ?? undefined, file: q.get("file") ?? undefined };
    case "write":
      return { name: "write", parent: q.get("parent") ?? undefined };
    case "sync":
      return { name: "sync" };
    default:
      return { name: "notfound", path: raw };
  }
}

export const app = $state({
  route: parse(location.hash) as Route,
  meta: null as Meta | null,
  metaError: null as string | null,
  tick: 0, // bumped whenever files change on disk or after a write
  changedOnDisk: false,
});

window.addEventListener("hashchange", () => {
  app.route = parse(location.hash);
  window.scrollTo({ top: 0 });
});

export function go(path: string) {
  location.hash = path.startsWith("#") ? path : `#${path}`;
}

export function refresh() {
  app.tick += 1;
}

let lastFingerprint: string | null = null;

export async function checkMeta() {
  try {
    const m = await get<Meta>("/api/meta");
    app.meta = m;
    app.metaError = null;
    if (lastFingerprint !== null && m.fingerprint !== lastFingerprint) {
      app.changedOnDisk = true;
      refresh();
      setTimeout(() => (app.changedOnDisk = false), 4000);
    }
    lastFingerprint = m.fingerprint;
  } catch (e) {
    app.metaError = e instanceof Error ? e.message : String(e);
  }
}

export function noteWrite() {
  // our own write: refetch, and take the new fingerprint without the notice
  lastFingerprint = null;
  refresh();
  void checkMeta();
}

export function startWatching() {
  void checkMeta();
  window.addEventListener("focus", () => void checkMeta());
  setInterval(() => {
    if (document.visibilityState === "visible") void checkMeta();
  }, 10000);
}
