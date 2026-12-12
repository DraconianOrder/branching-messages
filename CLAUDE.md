# Conversation Tree App

A local web app for reading, navigating and maintaining a two-person branching conversation repo: markdown point nodes in a shared git repo. The repo format is specified in `docs/conversation-schema.md`. That file is the source of truth for file formats. Read the relevant section before touching any code that reads or writes the conversation repo.

Claude Desktop (with separate skills) does all language work: splitting drafts, choosing parents, finding duplicates, writing summaries and digests. This app makes no LLM calls.

## Stack

- **Backend:** Python 3.12+, FastAPI, managed with `uv`. The core tree logic lives in a pure module with no web imports.
- **Frontend:** Svelte (or React), Vite, TypeScript. Cytoscape.js for the graph; markdown-it and KaTeX for rendering.
- **Tests:** pytest, and Playwright for end-to-end runs and screenshots.
- **Config:** `config.toml` (gitignored; `config.example.toml` is committed) holds `repo_path`, `me`, `them`, `dormant_weeks` and `fanout_cap`.

## Commands

- Start the app (the one command users run): `uv run convotree` (first run asks for repo path and initials, writing `config.toml`); `Start conversation app.cmd` / `start.command` wrap it
- Install / update Python deps: `uv sync`
- Run against the fixture (copy it first; never a real repo): `uv run convotree --config <tmp>/config.toml --today 2026-12-12`
- Unit + API tests: `uv run pytest --ignore=tests/e2e`
- Browser tests and screenshots (needs `uv run playwright install chromium` once): `uv run pytest tests/e2e`; screenshots land in `screenshots/` (gitignored)
- Frontend: `cd frontend && npm install`, then `npm run dev` (proxies /api to :8765) or `npm run build` (writes `src/convotree/static/`, which is committed so users need no Node); `npm run check` type-checks
- Core code: `src/convotree/core/` (pure, no web imports). Tests: `tests/`, fixture: `tests/fixtures/sample-repo/` (today is pinned to 2026-12-12 in tests).

## Hard rules

- **The conversation repo is separate from this repo.** Never create or edit a `CLAUDE.md` there.
- **Files are the source of truth.** Use no database, or at most a throwaway cache that is rebuilt from the files. Assume files can change outside the app at any time.
- **Never modify a node's body, or anything in `raw/`.**
- **Field ownership.** The app may change only:
  - `status`, `parked_by` and `parked_on` on any node
  - the user's own initials in `agreed_by`
  - its own files: `inbox/<me>/`, `state/<me>.md`, and new hand-written nodes by `me`
  - `log.md`, append-only, in the schema's exact line formats

  Everything else is read-only.
- **Round-trip frontmatter edits.** Keep key order, comments and the body byte-for-byte, so git diffs show only the changed fields. A test enforces this; keep it passing.
- **Never write derived files** (`index.md`, `digests/`). Compute the frontier and stats live, and show digests read-only with a staleness flag.
- **A malformed node never crashes a view.** It appears in the Problems list with the reason.
- **Git:** fast-forward-only pulls, and every commit and push is confirmed in the UI. Never run `reset`, `clean`, a force push or any history rewrite. On a conflict, show the git output and stop.

## Working practices

- Change tree logic only with tests. Use `tests/fixtures/sample-repo/` and extend it when adding cases, keeping it schema-valid except for the deliberately malformed nodes.
- Run Playwright tests against a temporary copy of the fixture, never a real conversation repo.
- After any UI change, run the app against the fixture, take Playwright screenshots of the affected views, and look at them before calling the work done.
- If the schema is ambiguous or seems wrong, ask rather than guess. Record any decision in **Schema decisions** below.
- Commit at the end of each coherent piece of work.

## Schema decisions

- 2026-12-12: **Two parents.** A node with no status of its own takes the most active of its parents' effective statuses: open > resolving > parked > resolved. That parent is its *dominant* parent and decides its branch root and ancestor path (first listed parent on a tie).
- 2026-12-12: **Open leaf.** Kind point/question/answer, effective status open, no children other than asides. A question answered by an `answers` link from elsewhere is not a leaf.
- 2026-12-12: **Awaiting X** skips questions whose effective status is parked or resolved.
- 2026-12-12: **Malformed nodes.** A file that yields an id (from `id` or the filename) stays in the views and is flagged. A missing or invalid `kind` counts as `point` for frontier maths. A node whose parents all fail to resolve is *unattached*: treated as its own branch root, effective status open, and it counts on the frontier. Unquoted `[[id|title]]` in YAML is recovered with a warning. Initials like `no`/`on` are never read as booleans.
- 2026-12-12: **Dormant.** An open branch root whose newest node with open effective status is at least `dormant_weeks` old (>= 7×weeks days). Only the topmost dormant root of a chain is listed.
- 2026-12-12: **Unpark** sets `status: open` (the node stays its own branch root) and blanks `parked_by`/`parked_on` if those keys exist. Park is refused on a node whose own status is resolving or resolved.
- 2026-12-12: **Agree** adds `me` to `agreed_by`; each root in `resolves` (or the conclusion's branch root if none) becomes `resolved` when both participants are in `agreed_by`, else `resolving`. Logs `resolve AGREED` per root.
- 2026-12-12: **Decline.** A hand-written non-aside reply to a conclusion that waits on me sets its root(s) back to `open` and logs `resolve DECLINED` (a checkbox, ticked by default).
- 2026-12-12: **Hand-written conclusion** gets `agreed_by: [me]`, `resolves` = the parent's branch root unless chosen, sets that root to `resolving`, and logs `resolve PROPOSED` before the `manual` line.
- 2026-12-12: **Round for hand-written nodes.** Reuse today's `YYYY-MM-DD-<me>` while any of its nodes is unpushed (not in the upstream branch), else the next suffix. Editable.
- 2026-12-12: **Digest staleness.** Read the date (and round) from the **Last activity** line (or a `last_activity`/`updated` frontmatter field if present). Stale if a node in the branch was created after that date, or log.md has a park/unpark/resolve line for a branch member dated after it.
- 2026-12-12: **catchup line** lists every newly seen round comma-separated (`none` if none) and always `fixed: 0`.
- 2026-12-12: **Inbox drafts stay local.** On the first draft save the app appends `/inbox/` to `.git/info/exclude` (untracked, per clone).

## Schema changes owed

<!-- Anything the app now does that the conversation schema, Project instructions or skills should be told about. One line each, with the date. -->
- 2026-12-12: **inbox/** `inbox/<me>/YYYY-MM-DD HHMM <short title>.md`; frontmatter `author`, `created: YYYY-MM-DD HH:MM`, `status: pending`; then a blank line and the draft verbatim, which may open with `Replying to: [[id|title]]` lines. Local only (`/inbox/` in `.git/info/exclude`). tree-reply should read it, save the draft to `raw/<me>/`, and remove the inbox file (the app lists every .md there as pending).
- 2026-12-12: **index.md** isn't read or written by the app; everything is computed live. Keep it only if skills (qmd-less search) or Obsidian need it.
- 2026-12-12: **state/<me>.md** written by "Mark all as seen": `person`, `last_caught_up` (today) and `last_round_seen` (latest round by them, compared by date then suffix); created if missing.
- 2026-12-12: **log.md** lines the app appends: `park`, `unpark`, `resolve PROPOSED` (hand-written conclusion), `resolve AGREED` (one per root), `resolve DECLINED` (hand-written reply to a waiting conclusion), `catchup` (`rounds seen:` comma-separated or `none`, `fixed: 0`), `manual` (one per hand-written node, after any resolve line). Never `reply`/`tend`. Titles have whitespace collapsed and ` | ` replaced with ` / `.
- 2026-12-12: The frontier trend only has points for `reply COMPLETED` lines; manual rounds don't log a frontier size.
- 2026-12-12: **Hand-written nodes** are written in schema key order: `id, title, aliases, author, kind, parent, status (new roots: open), awaiting (questions: them), created, round, summary:` (blank), non-empty typed links as block lists of quoted `"[[id|title]]"`, `agreed_by: [me]` (conclusions), `tags`. No `raw`, no `summary_by`.
- 2026-12-12: **Decline**: the app treats a non-aside reply to a conclusion waiting on the replier as declining it (root back to open). tree-reply should do the same.
- 2026-12-12: **Commit messages** for commits with no new round: `catchup <me>`, or `<me>: park X, agree Y…` built from the new log lines (or both, `catchup aa; aa: …`).
- 2026-12-12: **Digests**: a `last_activity: YYYY-MM-DD` (and `last_round:`) frontmatter field would make staleness exact; the app reads it if present, else the **Last activity** line.
- 2026-12-12: The Schema decisions above (two parents, open leaf, awaiting, dormant, malformed nodes, unpark, rounds) are new rules the schema text should state.
