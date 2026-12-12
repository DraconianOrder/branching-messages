# Conversation tree

A small app that runs on your own laptop and shows our branching conversation: what's new, what you owe, where every branch stands. It also does the chores: park a branch, agree to a conclusion, save a draft for Claude, write a node by hand, and pull and push with git.

It reads your local copy of the conversation repo. It never talks to the internet except through git, and it makes no AI calls: Claude Desktop does the language work.

## Setting up (once)

You need three things: **uv** (it runs the app), **git**, and your copy of the conversation repo.

1. **Install uv.**
   - Windows: open PowerShell and run
     ```powershell
     powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
     ```
   - macOS: open Terminal and run
     ```sh
     curl -LsSf https://astral.sh/uv/install.sh | sh
     ```
   Then close the window and open a new one, so it can find `uv`.
2. **Install git**, if you haven't. Windows: <https://git-scm.com/download/win> (GitHub Desktop alone isn't enough, because its git is hidden from other programs). macOS: run `xcode-select --install`.
3. **Get the app.** Clone this repo (or download it as a ZIP and unzip it) somewhere like `Documents`. You don't need Node or anything else: the built web page is included.
4. **Have the conversation repo cloned** somewhere on your laptop. You'll need its folder path in a moment.

### Starting it

- **Windows:** double-click **`Start conversation app.cmd`** in the app folder.
- **macOS:** double-click **`start.command`**. The first time, macOS may block it: right-click it, choose **Open**, then confirm.
- **Or from a terminal** in the app folder:
  ```sh
  uv run convotree
  ```

The first start takes a minute while uv fetches Python and the app's packages. Then it asks three questions: where your conversation repo is, your initials and your friend's initials. It saves the answers in `config.toml` and opens the app in your browser at <http://127.0.0.1:8765>.

To stop the app, close that window (or press Ctrl+C in it).

### Optional: qmd

Claude's duplicate search uses [qmd](https://www.npmjs.com/package/@tobilu/qmd). If you have Node, install qmd with `npm install -g @tobilu/qmd`. The app then runs `qmd embed` after every pull and commit. Without qmd the app works fine and just shows a note.

## Config

`config.toml` sits in the app folder. It's never committed. Each of you has your own. `config.example.toml` shows every option.

| Key | Meaning |
|---|---|
| `repo_path` | Your copy of the conversation repo. On Windows, use forward slashes (`"C:/Users/me/conversation"`) or single quotes. |
| `me`, `them` | Your initials and your friend's, as in node ids (`aa`, `bb`). |
| `dormant_weeks` | A branch with no new node for this many weeks is listed as dormant. Default 8. |
| `fanout_cap` | The hand-written form warns when one round opens more new branches than this. Default 2. |
| `port` | Optional. The app uses the next free port if this one is busy. |

## A round with the app

1. **Sync → Pull.** Gets your friend's latest nodes.
2. **Home.** One sentence tells you what's new, what you owe, and how many loose ends there are. Below it:
   - **You owe:** questions waiting on you (oldest first), and conclusions waiting for your agreement
   - **New since you last looked:** grouped by branch
   - **Frontier:** the number of open leaves, with its trend over the last 5 rounds
   - **Dormant:** branches that have gone quiet
   - **Waiting on them:** what your friend owes
   - **Problems:** files that don't parse or links that don't resolve, and why

   When you've read everything, **Mark all as seen**.
3. **Read** in the Outline, a Branch, or the Graph (see below).
4. **Reply.** Either write in the **Draft box** and let Claude file it later with *tree-reply*, or use **Write a node** to add a single node by hand.
5. **Park** branches you want to set aside, and **agree** to conclusions you accept. Both are on each node's page.
6. **Sync → Commit and push.** Review the exact files and the message, then confirm.

Nothing is ever written without showing you the exact file changes first. If a file changed on disk in the meantime (Claude, git or your friend), the app refuses and asks you to look again.

### The views

- **Outline:** the whole tree.
  - Keys: <kbd>j</kbd>/<kbd>k</kbd> move, <kbd>h</kbd>/<kbd>l</kbd> fold and unfold, <kbd>Enter</kbd> opens.
  - Each person writes in their own colour of ink. Highlighted titles are new since you last looked, and a small ring marks a loose end (an open leaf).
  - Parked and resolved branches start folded.
- **Node:** the point itself, with maths, plus what it replies to, its replies, its links, and what links to it. This is where you park, unpark and agree.
- **Branch:**
  - the path that led to a node, each step with its one-line summary
  - the tree below it
  - a *Transcript* tab that reads the branch in date order
  - Claude's digest, flagged when it's out of date
- **Graph:** every node and link at once, or just one branch. Solid lines are replies. Dashed lines are typed links, coloured by type. Click a node to open it.
- **Draft box:**
  - Write freely, with a live preview.
  - "Replying to" lines can be added from a search box.
  - Drafts are saved to `inbox/<you>/` on your laptop only: the app keeps that folder out of git.
- **Write a node:** follows the schema's *Writing by Hand* rules. Pick the kind, the parent(s) and the title, and write the body. Optional typed links are under a fold. The app fills in the id, date and round.
- **Sync:** pull, commit and push, and qmd. Output appears live.

### What the app changes in the conversation repo

Only these, and only after you confirm:

- `status`, `parked_by` and `parked_on` on any node (park, unpark, and resolving conclusions)
- your own initials in a conclusion's `agreed_by`
- new nodes you write by hand, with your initials
- `state/<you>.md`, when you mark things as seen
- `log.md`, by adding lines at the end only, in the schema's formats
- `inbox/<you>/`, for your drafts (plus one local line in `.git/info/exclude` that keeps it out of git)

It never edits anyone's words (node bodies, `raw/`), never edits other fields, and never writes `index.md` or `digests/`. Those are Claude's.

## Updating the app

In the app folder, run `git pull`, or download the new ZIP. Restart the app. No build step is needed.

## Troubleshooting

**"uv is not recognized" / "command not found: uv"**
Close the terminal and open a new one after installing uv. On macOS, if double-clicking `start.command` still can't find it, run `~/.local/bin/uv run convotree` once from Terminal.

**The Sync page says git isn't installed**
Install git (see Setting up), then restart the app. On Windows, GitHub Desktop's own git doesn't count. Check with `git --version` in a new terminal.

**Push fails asking for a username or password**
The app never types passwords, so git can't ask for one and stops. Push once from a terminal (`git push` in the conversation folder) or from GitHub Desktop. That saves your login in the system's credential manager, and the app's pushes work after that.

**"Not possible to fast-forward" when pulling**
You both committed since your last sync, so the histories have diverged. The app deliberately doesn't try to merge.
1. Open the conversation folder in a terminal and run `git pull`. That merges, and conflicts are rare because each of you writes your own files.
2. If `index.md` or anything in `digests/` conflicts, keep either side: Claude regenerates them.
3. If a `status` line conflicts, keep the more recent change according to `log.md`.

Then come back and push from the app.

**"The push was rejected"**
Your friend pushed first. Your commit is safe on your laptop. Click **Pull now**, then push again.

**qmd isn't found**
Install Node from <https://nodejs.org>, then run `npm install -g @tobilu/qmd` and restart the app. Until then the app skips `qmd embed`, and Claude's duplicate search won't see the newest nodes.

**The browser shows "Can't reach the app server"**
The app window was closed. Start it again.

**The page says the repo isn't found**
`repo_path` in `config.toml` points to the wrong place. Fix it and restart.

**The port is busy**
The app picks the next free port and prints the address. To pin one, set `port` in `config.toml`.

**A node shows up under Problems**
The file has a mistake, like a missing `kind` or a parent id with a typo. The message says which. Fix the file in any text editor (or ask its author). The app keeps showing the node meanwhile, and for a broken parent it suggests the node whose title matches.

## For developers

- Python package: `src/convotree/`
  - `core/` is pure logic with no web code
  - `server/` holds the FastAPI routes
  - `gitops.py` wraps git and qmd, and allows only non-destructive git commands
- Frontend: Svelte 5, Vite and TypeScript in `frontend/`. It builds into `src/convotree/static/`, which is committed.
- Tests: `tests/`, using the sample conversation in `tests/fixtures/sample-repo/`.

```sh
uv sync                                   # install
uv run pytest --ignore=tests/e2e          # unit and API tests
uv run playwright install chromium        # once, for browser tests
uv run pytest tests/e2e                   # browser tests; screenshots go to screenshots/
cd frontend && npm install && npm run dev # UI dev server on :5173, proxying the API on :8765
npm run build                             # rebuild src/convotree/static/ (commit the result)
```

To try the app against the sample, copy `tests/fixtures/sample-repo` somewhere else first (never point the app at the fixture inside this repo). Then run `uv run convotree --config <your test config> --today 2026-12-12`.

`docs/conversation-schema.md` is the file-format spec. `CLAUDE.md` records the rules the app follows and the decisions made where the schema is silent.
