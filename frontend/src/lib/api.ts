// Types mirror src/convotree/core/views.py.

export type Kind = "point" | "question" | "answer" | "conclusion" | "aside";
export type Status = "open" | "parked" | "resolving" | "resolved";

export interface Brief {
  id: string;
  title: string;
  author: string | null;
  kind: Kind | null;
  effective_kind: Kind;
  status: Status | null;
  eff_status: Status;
  created: string | null;
  round: string | null;
  summary: string | null;
  parents: string[];
  dominant_parent: string | null;
  children: string[];
  branch_root: string;
  open_leaf: boolean;
  unread: boolean;
  unattached: boolean;
  awaiting: string | null;
  answered: boolean | null;
  agreed_by: string[];
  problem: "error" | "warning" | null;
  age_weeks?: number | null;
  branch_title?: string;
}

export interface Problem {
  path: string;
  severity: "error" | "warning";
  message: string;
  node_id: string | null;
  title?: string;
  author?: string;
}

export interface Edge {
  source: string;
  target: string;
  type: string;
  dominant?: boolean;
}

export interface TreePayload {
  nodes: Record<string, Brief>;
  top_roots: string[];
  last_activity: Record<string, string | null>;
  edges: Edge[];
  frontier: string[];
}

export interface HistoryPoint {
  date: string | null;
  person: string | null;
  round: string | null;
  before: number;
  after: number;
}

export interface NewGroup {
  root: Brief;
  top_root: Brief;
  nodes: Brief[];
  newest: string | null;
}

export interface HomePayload {
  me: string;
  them: string;
  today: string;
  last_caught_up: string | null;
  last_round_seen: string | null;
  awaiting_me: Brief[];
  awaiting_them: Brief[];
  conclusions_awaiting_me: (Brief & { roots: Brief[] })[];
  conclusions_awaiting_them: Brief[];
  new_since_seen: { count: number; rounds: string[]; groups: NewGroup[] };
  frontier: { size: number; history: HistoryPoint[]; leaves: Brief[] };
  dormant: (Brief & { last_activity: string; weeks: number })[];
  problems: Problem[];
  stats: { nodes: number; branches: Record<string, number>; dormant_weeks: number };
}

export interface LinkRef {
  type: string;
  node?: Brief;
  missing?: string;
  display?: string | null;
}

export interface NodePayload extends Brief {
  path: string;
  body: string;
  meta: [string, unknown][];
  raw: string | null;
  summary_by: string | null;
  parked_by: string | null;
  parked_on: string | null;
  tags: string[];
  parent_nodes: Brief[];
  missing_parents: { id: string; display: string | null; suggest: Brief | null }[];
  child_nodes: Brief[];
  links_out: LinkRef[];
  backlinks: LinkRef[];
  ancestors: Brief[];
  problems: Problem[];
  actions: { park?: boolean; unpark?: boolean; agree?: boolean };
  branch_root_node: Brief;
  has_digest: boolean;
  conclusion_roots: Brief[];
  me: string;
  them: string;
}

export interface TreeNode extends Brief {
  ref?: boolean;
  children_tree: TreeNode[];
}

export interface DigestInfo {
  path: string;
  body: string;
  last_activity: string | null;
  round: string | null;
  stale: boolean | null;
  reasons: string[];
  newer_nodes?: string[];
}

export interface BranchPayload {
  focus: Brief;
  branch_root: Brief;
  ancestors: Brief[];
  tree: TreeNode;
  subtree_size: number;
  open_leaves: string[];
  digest: DigestInfo | null;
  transcript: (Brief & { body: string; in_subtree: boolean })[];
  last_activity: string | null;
}

export interface Meta {
  version: string;
  me: string;
  them: string;
  repo_path: string;
  repo_exists: boolean;
  fingerprint: string;
  today: string;
  settings: { dormant_weeks: number; fanout_cap: number };
  tools: { git: boolean; qmd: boolean };
  counts: { nodes: number; problems: number };
}

export interface FileChange {
  path: string;
  op: "create" | "modify" | "append" | "delete";
  summary: string[];
  diff: string;
}

export interface Plan {
  token: string;
  action: string;
  title: string;
  changes: FileChange[];
  warnings: string[];
  result: Record<string, unknown>;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const body = await res.json();
      msg = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(res.status, msg);
  }
  return res.json() as Promise<T>;
}

export async function get<T>(path: string): Promise<T> {
  return handle<T>(await fetch(path, { headers: { Accept: "application/json" } }));
}

export async function send<T>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json", "X-Convotree": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return handle<T>(res);
}
