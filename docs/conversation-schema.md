# Branching Conversation Repo — Schema

## Purpose

A shared git repo holding a long-running, two-person conversation as a
graph of small **point** nodes instead of a linear chat. Each participant
writes replies in their own words. Claude (Claude Desktop + Filesystem
MCP) splits each draft into points, attaches every point to the point it
answers, checks for duplicates with qmd, proposes typed cross-links, and
keeps the derived views (frontier index, branch digests) up to date.

Either participant may also work entirely by hand with no LLM, so every
format here is readable and writable in a plain text editor or Obsidian
(see Writing by Hand).

Design goals, in priority order:

1. **Keep the open frontier small.** Parking and resolving branches must
   be cheap. Growth is the main failure mode of branching conversations.
2. **Make re-entry after weeks easy:** what's new, what's waiting on me,
   where were we.
3. **Make duplicates and connections visible** without rewriting anyone's
   words.
4. **Never lose or alter what a person actually wrote.**

## Participants

Each person's Project instructions define `me` and `them` as two
lowercase initials, e.g. `aa` and `bb`. These appear in ids, `raw/`
folder names, `author`, `awaiting`, `parked_by` and `agreed_by`.

## How a Round Works

```mermaid
flowchart LR
    A[git pull] --> B[qmd embed]
    B --> C[Catch up<br/>tree-catchup]
    C --> D[Write a free-form draft]
    D --> E[Split, attach, dedup,<br/>propose links<br/>tree-reply]
    E --> F{Author confirms plan}
    F -->|edits| E
    F -->|yes| G[Write nodes,<br/>regenerate index + digests]
    G --> H[git commit + push]
```

A **round** is one sent batch of replies by one person. Its id is
`YYYY-MM-DD-<initials>`, e.g. `2026-12-12-aa`. If someone sends twice in
a day, append `b`, `c`, … (`2026-12-12-aa-b`).

## Directory Layout

```
CLAUDE.md                # this file — the authoritative schema
raw/
  aa/                    # aa's drafts, verbatim, immutable
  bb/
nodes/                   # one file per point, flat, both authors
digests/                 # DERIVED: "where were we" page per active branch
state/
  aa.md                  # aa's catch-up marker (only aa's sessions edit it)
  bb.md
index.md                 # DERIVED: the frontier
log.md                   # append-only, shared, chronological
outputs/
  tend-YYYY-MM-DD.md     # tend (maintenance) reports
templates/
  node.md                # blank node for writing by hand
```

**Source of truth:** `raw/`, `nodes/`, `state/`, `log.md`.
**Derived** (regenerable from `nodes/` at any time): `index.md`,
`digests/`. On a git merge conflict in a derived file, keep either side
and regenerate it. Never hand-merge a derived file.

## Nodes

### Ids and filenames

- Id = `<author initials>-<4-digit counter>`, e.g. `aa-0042`. Each
  author's counter is independent: the next id is the highest existing
  `aa-` number + 1. Each person only creates their own ids, so parallel
  writing never collides.
- Filename = id: `nodes/aa-0042.md`. Titles can change; ids don't, so
  links never break. Unlike the wiki, **filenames are not titles.**
- Links use the id with the title as display text:
  `[[aa-0042|Entropy is missing information]]`. The display text is
  cosmetic. If a title changes, stale display text elsewhere is fine
  (tend refreshes it).

### Frontmatter

```yaml
---
id: aa-0042
title: Entropy is missing information   # ≤ 10 words, sentence case, states the point
aliases: [Entropy is missing information]  # same as title, for Obsidian
author: aa
kind: point             # point | question | answer | conclusion | aside
parent: "[[bb-0031|Heat death is inevitable]]"   # omit for a new root; a list of two for a synthesis
status: open            # only on branch roots — see Status
awaiting: bb            # questions only: who owes an answer
created: 2026-12-12
round: 2026-12-12-aa
raw: raw/aa/2026-12-12 Re heat death and entropy.md
summary: Treats entropy as observer-relative missing information rather than physical disorder.
summary_by: claude      # claude | author
# Typed links: lists of "[[id|title]]". Omit any that are empty.
duplicates: []
see_also: []
contradicts: []
answers: []
generalises: []
resolves: []            # conclusion nodes only
agreed_by: []           # conclusion nodes only
parked_by:              # with status: parked
parked_on:
tags: []
---
```

**Body** = the author's words for this point, copied verbatim from the
draft. Claude never rewords a body. Whitespace may be normalised. The
body may open with one `> re:` line quoting the part of a long parent
being answered.

### Field ownership

Most fields belong to the node's author. A few may be changed by either
participant's session, because parking and resolving touch the other
person's nodes.

| Fields | Who may change them |
|---|---|
| body, title, kind, parent, typed links, awaiting, tags | Author only |
| status, parked_by, parked_on | Either participant |
| agreed_by | Either, but only to add or remove **their own** initials |
| summary, summary_by | Either, but only while `summary` is blank or `summary_by: claude` |

### Kinds

| kind | Meaning |
|---|---|
| point | A claim, idea, explanation or observation |
| question | Asks the other person something. Sets `awaiting` |
| answer | Replies to a question. Its parent is the question |
| conclusion | Proposes how a branch ends. See Resolving |
| aside | Tangent or banter worth keeping but not expecting a reply. Never counts toward the frontier |

### Edges and typed links

- **Parent edges** make the tree. A node with two parents is a synthesis
  that joins two branches.
- **Typed links** make it a graph. They are always written on the
  **newer** node only, pointing back at older nodes. Backlinks come from
  Obsidian or derived views. This means adding links never edits someone
  else's file.

| Link | Use when the newer node… |
|---|---|
| duplicates | makes substantially the same point as an older node (the older node is canonical) |
| see_also | is related to an older node in another branch |
| contradicts | disagrees with an older node |
| answers | answers a question that lives in another branch |
| generalises | states a general case of an older, more specific point |

Links are proposed by Claude and confirmed by the author before writing.
Nothing is merged or deleted because of a duplicate. The duplicate link
is the record.

### Status

A **branch root** is any node with a `status` field. Every node with no
parent has one. A node's **effective status** is the status of its
nearest ancestor-or-self that has one. Setting status on a node
mid-tree therefore splits off that subtree.

| Status | Meaning | Who |
|---|---|---|
| open | Default; in play | — |
| parked | Set aside, no stigma, no reason needed. Sets `parked_by`, `parked_on` | Either person may park or unpark |
| resolving | A conclusion node exists that one person has agreed to | Set automatically |
| resolved | Both participants are in the conclusion's `agreed_by` | Set automatically |

**Resolving a branch:** someone writes a `conclusion` node (their own
words; Claude may offer a draft for them to edit) whose parent is the
branch's latest node and whose `resolves` names the branch root. It
starts with `agreed_by: [<writer>]` and sets the root to `resolving`.
When the other person adds their initials to `agreed_by`, the root
becomes `resolved`. If they disagree, they reply to the conclusion
instead, and the root returns to `open`.

### The frontier

- **Open leaf:** a node of kind point, question or answer, with no
  children, whose effective status is open.
- **Frontier size:** the number of open leaves. This is the number to
  keep small, and it's logged every round.
- **Awaiting X:** questions with `awaiting: X` and no `answer` child (and
  no node elsewhere linking to them with `answers`).
- **Dormant:** an open branch with no new node for the dormant threshold
  (see Settings).

## Other Files

### raw/

The draft exactly as written, saved before anything else happens, as
`raw/<initials>/YYYY-MM-DD <short title>.md` (Windows-safe characters,
real spaces). Frontmatter: `author`, `date`, `round`. Never modified
after creation. The mapping from draft to nodes lives in `log.md` and in
each node's `raw` field.

### digests/

`digests/<root id>.md`, one per open or resolving branch root with at
least the digest threshold of nodes. A digest is Claude's synthesis,
labelled as such, and cites node ids for every claim:

- **Path:** the chain from the top-level root down to this root, one
  line per node
- **Where it stands:** 2–4 sentences on the current state of the argument
- **Agreed so far** and **still disputed:** short bullets
- **Owed:** open questions and who owes them
- **Last activity:** date and round

Regenerate a digest whenever its branch gains a node or changes status.

### index.md

Regenerated after every write session, in this order:

1. **Awaiting `aa`** and **awaiting `bb`:** questions with links and dates.
2. **Open branches:** a table of root, title, open leaves, last activity
   and digest link, sorted by last activity, newest first.
3. **Resolving**, **Parked**, then **Resolved** (the last 20).
4. **Stats:** total nodes, frontier size, frontier size over the last 5
   rounds (from `log.md`), and a dormant count.

### state/\<initials\>.md

```yaml
---
person: aa
last_caught_up: 2026-12-12
last_round_seen: 2026-12-01-bb
---
```

Only that person's sessions edit it, so it never conflicts.

### log.md

Append-only. One line per event:

```
## [YYYY-MM-DD] reply STARTED | aa | 2026-12-12-aa | raw: <file> | planned: <N> nodes
## [YYYY-MM-DD] reply COMPLETED | aa | 2026-12-12-aa | nodes: aa-0042–aa-0047 | links: <N> | frontier: 14 → 16
## [YYYY-MM-DD] catchup | aa | rounds seen: 2026-12-01-bb | new nodes: <N> | fixed: <N>
## [YYYY-MM-DD] park | aa | <id> <title>
## [YYYY-MM-DD] unpark | aa | <id> <title>
## [YYYY-MM-DD] resolve PROPOSED | aa | <root id> <title> | conclusion: <id>
## [YYYY-MM-DD] resolve AGREED | bb | <root id> <title>
## [YYYY-MM-DD] resolve DECLINED | bb | <root id> <title> | reply: <id>
## [YYYY-MM-DD] manual | bb | <ids>
## [YYYY-MM-DD] tend | report: outputs/tend-YYYY-MM-DD.md | fixes applied: <N>
```

A `reply STARTED` with no matching `COMPLETED` means a session stalled.
Next time, reconcile `nodes/` against the planned count before doing
anything else.

## Settings

- **Fan-out cap: 2.** A round should open at most 2 new branches, counting
  new roots and points that start a new sub-thread instead of continuing
  an existing chain. Claude flags rounds over the cap and suggests
  parking or holding points back, but never blocks.
- **Dormant threshold: 8 weeks** without a new node.
- **Tend cadence:** suggest a tend pass every 5 reply rounds (either
  author's).
- **Digest threshold: 3 nodes** in a branch.

## Duplicate Detection — qmd

```bash
npm install -g @tobilu/qmd
qmd collection add ./nodes --name nodes
qmd collection add ./raw --name raw
qmd context add qmd://nodes "Point nodes of a two-person branching conversation"
qmd context add qmd://raw "Verbatim drafts of each reply round"
qmd embed           # after every git pull and every write session
```

Wire qmd in as its own MCP server in `claude_desktop_config.json`, next
to Filesystem. The MCP gives `query`/`get` but **not** `embed`, so run
`qmd embed` from a terminal or on a Task Scheduler interval (it's
incremental and cheap).

Nodes written in the current session aren't indexed yet, so Claude
compares the session's new points against each other directly as well
as querying qmd.

**Procedure for each new point:** `query` its body against `nodes` for
the top 5. Read each candidate and judge it: same claim → `duplicates`;
related → `see_also`, `contradicts`, `generalises` or `answers`;
unrelated → nothing. Embeddings find "related", not "same", so the
judgement is Claude's and the decision is the author's.

**If qmd is unavailable,** search titles and summaries in `index.md` and
use Filesystem `search_files` on distinctive keywords. Say in the plan
that duplicate recall is reduced.

## Sync — git

There is no shell access, so git is always the person's job:

- **Before a session:** `git pull`, then `qmd embed`.
- **After a session:** `git add -A && git commit -m "<round id | catchup
  <initials> | tend>" && git push`.

Conflicts are rare because each person creates only their own node
files. If one occurs:

- **Derived file:** regenerate it.
- **Status field on a node:** keep the more recent change according to
  `log.md`.
- **Anything else:** ask the person.

## Writing by Hand

Without Claude:

1. `git pull`.
2. Copy `templates/node.md` to `nodes/<you>-<next number>.md`.
3. Fill in `id`, `title`, `author`, `kind`, `parent`, `created` and
   `round`. Leave `summary` blank.
4. Write one point per file. More points means more files.
5. Optionally add a `manual` line to `log.md`.
6. Commit and push.

Don't edit `index.md` or `digests/`. The next Claude session from either
person validates hand-written nodes, fills blank summaries
(`summary_by: claude`) and regenerates the derived files.

## Desktop + Filesystem MCP Notes

- **This file isn't read automatically.** A trimmed copy lives in each
  person's Claude Project instructions. Update that copy by hand when
  this file changes materially; Claude can't edit Project instructions.
- **Config** (`claude_desktop_config.json`; on Windows
  `%APPDATA%\Claude\claude_desktop_config.json`):

  ```json
  {
    "mcpServers": {
      "filesystem": {
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\path\\to\\conversation-repo"]
      },
      "qmd": { "command": "qmd", "args": ["mcp"] }
    }
  }
  ```
- **Approval prompts:** a reply round touches several files (raw, nodes,
  digests, index, log). Allow the Filesystem connector for this folder
  for the session, or each round becomes many click-throughs.
- **Skills:** each person adds `tree-reply`, `tree-catchup` and
  `tree-tend` to their Claude account.

## First-time Setup

1. One person creates a private GitHub repo and adds the other as a
   collaborator.
2. Add this `CLAUDE.md`, `templates/node.md`, and empty `raw/aa/`,
   `raw/bb/`, `nodes/`, `digests/`, `state/` and `outputs/` folders
   (git ignores empty folders, so put a `.gitkeep` in each), plus an
   empty `log.md`.
3. Each person clones it, sets up the Project instructions with their
   own initials as `me`, and runs the qmd collection commands above.
4. Either person files the first round with tree-reply. Each of its
   points becomes a new root.

## Obsidian Notes

- **Graph view** shows the tree and cross-links. Colour groups by
  `author` or `status` make the frontier visible at a glance.
- Mermaid blocks render natively, so digests and catch-up reports can
  include branch diagrams.
- Typed-link properties are wikilinks, so they show up as backlinks on
  the older node automatically.
