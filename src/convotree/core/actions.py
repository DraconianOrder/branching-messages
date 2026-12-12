"""Write actions as change plans.

Every write is two steps. First an action builds a ChangePlan: each file it
will create, modify, append to or delete, with the exact new bytes and a diff.
The UI shows that plan. Then apply_plan() writes it, but only if every file
is still byte-for-byte what the plan was built from; otherwise it raises
PlanConflict and nothing is written.

apply_plan() also enforces the field-ownership rules on its own, as a second
line of defence: it refuses any change outside the files the app owns, and
any node edit that touches more than status, parked_by, parked_on and the
user's own initials in agreed_by.
"""

from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import os
import re
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from . import logfile
from .fmedit import FrontmatterEditError, FrontmatterEditor, yaml_scalar
from .model import KINDS, LINK_TYPES, STATE_KEY_ORDER
from .parse import load_yaml, parse_node_file, split_frontmatter
from .rounds import choose_round, parse_round, round_key
from .tree import Conversation

OWNED_NODE_FIELDS = {"status", "parked_by", "parked_on", "agreed_by"}
NODE_PATH_RE = re.compile(r"^nodes/([a-z]{2})-\d{4,}\.md$")
WINDOWS_BAD = '<>:"/\\|?*'


class ActionError(Exception):
    """The action can't be planned (bad input, wrong state)."""


class PlanConflict(Exception):
    """A file changed on disk after the plan was built."""


class NotAllowed(Exception):
    """The plan would write somewhere the app doesn't own."""


@dataclass
class FileChange:
    path: str
    op: str  # create | modify | append | delete
    before: bytes | None
    after: bytes | None
    summary: list[str] = field(default_factory=list)

    @property
    def before_hash(self) -> str | None:
        return hashlib.sha256(self.before).hexdigest() if self.before is not None else None

    def diff(self) -> str:
        a = (self.before or b"").decode("utf-8", errors="replace").splitlines(keepends=True)
        b = (self.after or b"").decode("utf-8", errors="replace").splitlines(keepends=True)
        a = [x.rstrip("\r\n") + "\n" for x in a]
        b = [x.rstrip("\r\n") + "\n" for x in b]
        fromfile = "/dev/null" if self.before is None else f"a/{self.path}"
        tofile = "/dev/null" if self.after is None else f"b/{self.path}"
        return "".join(difflib.unified_diff(a, b, fromfile, tofile, n=2))

    def to_dict(self) -> dict:
        return {"path": self.path, "op": self.op, "summary": self.summary, "diff": self.diff()}


@dataclass
class ChangePlan:
    action: str
    title: str
    changes: list[FileChange]
    warnings: list[str] = field(default_factory=list)
    result: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "title": self.title,
            "changes": [c.to_dict() for c in self.changes],
            "warnings": self.warnings,
            "result": self.result,
        }


# ----------------------------------------------------------------- apply


def apply_plan(root: Path, plan: ChangePlan, me: str) -> None:
    root = Path(root)
    for ch in plan.changes:
        check_allowed(ch, me)
    for ch in plan.changes:
        p = root / ch.path
        current = p.read_bytes() if p.exists() else None
        if current != ch.before:
            raise PlanConflict(f"{ch.path} changed on disk since this was prepared")
    for ch in plan.changes:
        p = root / ch.path
        if ch.op == "delete":
            p.unlink()
            continue
        assert ch.after is not None
        _atomic_write(p, ch.after)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".convotree-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def check_allowed(ch: FileChange, me: str) -> None:
    """Refuse anything outside the app's field- and file-ownership rules."""
    path = ch.path
    if ".." in path.split("/") or path.startswith("/"):
        raise NotAllowed(f"{path}: not a plain repo-relative path")
    if path == "log.md":
        if ch.op not in ("append", "create") or ch.after is None or not ch.after.startswith(ch.before or b""):
            raise NotAllowed("log.md is append-only")
        return
    if path == ".git/info/exclude":
        if ch.after is None or not ch.after.startswith(ch.before or b""):
            raise NotAllowed(".git/info/exclude is append-only for the app")
        return
    if path == f"state/{me}.md":
        if ch.op not in ("create", "modify"):
            raise NotAllowed(f"{path}: only create or modify")
        return
    if re.fullmatch(rf"inbox/{re.escape(me)}/[^/]+\.md", path):
        return
    m = NODE_PATH_RE.match(path)
    if m:
        if ch.op == "create":
            if m.group(1) != me or ch.before is not None:
                raise NotAllowed(f"{path}: the app only creates new nodes with your own initials")
            return
        if ch.op == "modify":
            _check_node_edit(path, ch.before or b"", ch.after or b"", me)
            return
        raise NotAllowed(f"{path}: nodes are never deleted or appended to")
    raise NotAllowed(f"{path}: the app doesn't write here")


def _check_node_edit(path: str, before: bytes, after: bytes, me: str) -> None:
    a = split_frontmatter(before.decode("utf-8"))
    b = split_frontmatter(after.decode("utf-8"))
    if a is None or b is None:
        raise NotAllowed(f"{path}: frontmatter missing")
    if a.body != b.body:
        raise NotAllowed(f"{path}: the body would change")
    ma = load_yaml(a.fm_text) or {}
    mb = load_yaml(b.fm_text) or {}
    changed = {k for k in set(ma) | set(mb) if ma.get(k) != mb.get(k)}
    if not changed <= OWNED_NODE_FIELDS:
        raise NotAllowed(f"{path}: would change {', '.join(sorted(changed - OWNED_NODE_FIELDS))}")
    if "agreed_by" in changed:
        old = set(_list(ma.get("agreed_by")))
        new = set(_list(mb.get("agreed_by")))
        if (old ^ new) - {me}:
            raise NotAllowed(f"{path}: agreed_by may only gain or lose your own initials")


def _list(v) -> list:
    if v is None:
        return []
    return list(v) if isinstance(v, list) else [v]


# ------------------------------------------------------------------ actions


@dataclass
class NewNodeSpec:
    title: str
    kind: str
    body: str
    parents: list[str] = field(default_factory=list)
    awaiting: str | None = None
    links: dict[str, list[str]] = field(default_factory=dict)  # typed links except resolves
    resolves: list[str] | None = None
    round: str | None = None
    decline: bool = True
    tags: list[str] = field(default_factory=list)


class Actions:
    def __init__(self, conv: Conversation, root: Path, now: dt.datetime | None = None, is_pushed: Callable[[str], bool] | None = None):
        self.conv = conv
        self.root = Path(root)
        self.now = now or dt.datetime.now()
        self.today = conv.today
        self.me = conv.settings.me
        self.them = conv.settings.them
        self.is_pushed = is_pushed or (lambda path: False)

    # ------------------------------------------------------------ helpers

    def _read(self, path: str) -> bytes | None:
        p = self.root / path
        return p.read_bytes() if p.exists() else None

    def _node(self, node_id: str):
        n = self.conv.nodes.get(node_id)
        if n is None:
            raise ActionError(f"no node {node_id}")
        return n

    def _node_text(self, node_id: str) -> tuple[bytes, str]:
        n = self._node(node_id)
        data = self._read(n.path)
        if data is None:
            raise ActionError(f"{n.path} no longer exists")
        try:
            return data, data.decode("utf-8")
        except UnicodeDecodeError as e:
            raise ActionError(f"{n.path} isn't valid UTF-8, so the app won't edit it") from e

    def _edit_node(self, node_id: str, edits: dict[str, str | None], add: dict[str, str] | None = None, pending: dict[str, FileChange] | None = None) -> FileChange:
        """Build (or extend) the change for one node file."""
        n = self._node(node_id)
        if pending is not None and n.path in pending:
            ch = pending[n.path]
            before, text = ch.before, (ch.after or b"").decode("utf-8")
        else:
            before, text = self._node_text(node_id)
            ch = None
        try:
            ed = FrontmatterEditor(text)
            for k, v in edits.items():
                ed.set(k, v)
            for k, v in (add or {}).items():
                ed.add_to_list(k, v)
            new_text = ed.apply()
        except FrontmatterEditError as e:
            raise ActionError(f"{n.path}: {e}") from e
        summary = _field_summary(text, new_text)
        if ch is None:
            ch = FileChange(n.path, "modify", before, new_text.encode("utf-8"), summary)
            if pending is not None:
                pending[n.path] = ch
        else:
            ch.after = new_text.encode("utf-8")
            ch.summary = _field_summary(ch.before.decode("utf-8"), new_text)
        return ch

    def _log_change(self, lines: list[str]) -> FileChange:
        before = self._read("log.md")
        text = before.decode("utf-8") if before is not None else None
        after = logfile.append_lines(text, lines).encode("utf-8")
        return FileChange("log.md", "append" if before is not None else "create", before, after, [f"+ {line}" for line in lines])

    # --------------------------------------------------------- park/unpark

    def park(self, node_id: str) -> ChangePlan:
        n = self._node(node_id)
        warnings = []
        if n.status == "parked":
            raise ActionError(f"{node_id} is already parked")
        if n.status in ("resolving", "resolved"):
            raise ActionError(f"{node_id} is {n.status}; agree to or reply to its conclusion instead of parking it")
        eff = self.conv.eff_status[node_id]
        if eff != "open":
            root = self.conv.branch_root_of[node_id]
            warnings.append(f"{node_id} is already {eff} through {root}; parking it here makes it a branch root of its own")
        if self.conv.parents[node_id] and n.status is None:
            size = len(self.conv.subtree(node_id))
            warnings.append(f"This splits {node_id} and its {size - 1} descendant(s) off into their own parked branch")
        ch = self._edit_node(node_id, {"status": "parked", "parked_by": self.me, "parked_on": self.today.isoformat()})
        log = self._log_change([logfile.park_line(self.today, self.me, node_id, n.title)])
        return ChangePlan("park", f"Park {node_id} {n.title}", [ch, log], warnings, {"node_id": node_id})

    def unpark(self, node_id: str) -> ChangePlan:
        n = self._node(node_id)
        if n.status != "parked":
            raise ActionError(f"{node_id} isn't parked")
        edits: dict[str, str | None] = {"status": "open"}
        for k in ("parked_by", "parked_on"):
            if k in n.meta:
                edits[k] = None
        ch = self._edit_node(node_id, edits)
        log = self._log_change([logfile.unpark_line(self.today, self.me, node_id, n.title)])
        return ChangePlan("unpark", f"Unpark {node_id} {n.title}", [ch, log], [], {"node_id": node_id})

    # ---------------------------------------------------------------- agree

    def agree(self, conclusion_id: str) -> ChangePlan:
        n = self._node(conclusion_id)
        if n.kind != "conclusion":
            raise ActionError(f"{conclusion_id} is a {n.kind or 'node with no kind'}, not a conclusion")
        if self.me in n.agreed_by:
            raise ActionError(f"you have already agreed to {conclusion_id}")
        roots = self.conv.conclusion_roots(conclusion_id)
        if not roots:
            raise ActionError(f"{conclusion_id} doesn't name a branch root in `resolves`")
        warnings = []
        if not n.links.get("resolves"):
            warnings.append(f"{conclusion_id} has no `resolves` link; using its branch root {roots[0]}")
        pending: dict[str, FileChange] = {}
        self._edit_node(conclusion_id, {}, {"agreed_by": self.me}, pending)
        agreed = set(n.agreed_by) | {self.me}
        target = "resolved" if {self.me, self.them} <= agreed else "resolving"
        lines = []
        for r in roots:
            rn = self._node(r)
            if rn.status != target:
                self._edit_node(r, {"status": target}, None, pending)
            lines.append(logfile.resolve_agreed_line(self.today, self.me, r, rn.title))
        changes = list(pending.values()) + [self._log_change(lines)]
        verb = "resolves" if target == "resolved" else "moves to resolving"
        return ChangePlan("agree", f"Agree to {conclusion_id} {n.title}", changes, warnings + [f"The branch {verb}: " + ", ".join(roots)], {"node_id": conclusion_id})

    # ------------------------------------------------------------ mark seen

    def mark_seen(self) -> ChangePlan:
        conv = self.conv
        new_nodes = conv.new_since_seen()
        rounds = conv.rounds_after_seen()
        latest = conv.latest_round_of(self.them)
        current = conv.last_round_seen()
        if latest is None or (round_key(current) is not None and round_key(latest) is not None and round_key(latest) <= round_key(current)):
            latest = current
        path = f"state/{self.me}.md"
        before = self._read(path)
        if before is None:
            text = "---\n" f"person: {self.me}\n" f"last_caught_up: {self.today.isoformat()}\n" f"last_round_seen: {latest or ''}\n" "---\n"
            text = text.replace("last_round_seen: \n", "last_round_seen:\n")
            ch = FileChange(path, "create", None, text.encode("utf-8"), ["new file"])
        else:
            old = before.decode("utf-8")
            try:
                ed = FrontmatterEditor(old, STATE_KEY_ORDER)
                ed.set("person", self.me)
                ed.set("last_caught_up", self.today.isoformat())
                ed.set("last_round_seen", latest)
                new = ed.apply()
            except FrontmatterEditError as e:
                raise ActionError(f"{path}: {e}") from e
            ch = FileChange(path, "modify", before, new.encode("utf-8"), _field_summary(old, new))
        log = self._log_change([logfile.catchup_line(self.today, self.me, rounds, len(new_nodes), 0)])
        return ChangePlan("mark-seen", "Mark everything as seen", [ch, log], [], {"rounds": rounds, "new_nodes": len(new_nodes)})

    # ------------------------------------------------------------- new node

    def default_round(self) -> str:
        return choose_round(self.today, self.me, ((n.round, n.path) for n in self.conv.nodes.values()), self.is_pushed)

    def new_node(self, spec: NewNodeSpec) -> ChangePlan:
        conv = self.conv
        warnings: list[str] = []
        title = " ".join((spec.title or "").split())
        if not title:
            raise ActionError("a title is required")
        if len(title.split()) > 10:
            warnings.append("The schema asks for titles of at most 10 words")
        if spec.kind not in KINDS:
            raise ActionError(f"kind must be one of {', '.join(KINDS)}")
        if not spec.body.strip():
            raise ActionError("the body is empty")
        parents = []
        for p in spec.parents:
            p = p.strip()
            if p and p not in parents:
                parents.append(p)
        if len(parents) > 2:
            raise ActionError("at most two parents (two makes a synthesis)")
        for p in parents:
            self._node(p)
        if spec.kind in ("answer", "conclusion") and not parents:
            raise ActionError(f"an {spec.kind} needs a parent")
        if spec.kind == "answer" and conv.nodes[parents[0]].kind != "question":
            warnings.append(f"An answer's parent is normally a question; {parents[0]} is a {conv.nodes[parents[0]].kind}")

        node_id = conv.next_id(self.me)
        path = f"nodes/{node_id}.md"
        if self._read(path) is not None:
            raise ActionError(f"{path} already exists; reload and try again")
        rnd = (spec.round or "").strip() or self.default_round()
        pr = parse_round(rnd)
        if pr is None or pr.initials != self.me:
            raise ActionError(f"round {rnd!r} should look like YYYY-MM-DD-{self.me} (optionally -b, -c…)")

        awaiting = spec.awaiting
        if spec.kind == "question":
            awaiting = awaiting or self.them
        else:
            awaiting = None

        links: dict[str, list[str]] = {}
        for lt in LINK_TYPES:
            if lt == "resolves":
                continue
            ids = [x.strip() for x in spec.links.get(lt, []) if x.strip()]
            for x in ids:
                self._node(x)
            if ids:
                links[lt] = ids

        pending: dict[str, FileChange] = {}
        log_lines: list[str] = []
        resolves: list[str] = []
        if spec.kind == "conclusion":
            resolves = [x for x in (spec.resolves or []) if x] or [conv.branch_root_of[parents[0]]]
            for r in resolves:
                rn = self._node(r)
                if rn.status in ("resolving", "resolved"):
                    warnings.append(f"{r} is already {rn.status}")
                if rn.status != "resolving":
                    self._edit_node(r, {"status": "resolving"}, None, pending)
                log_lines.append(logfile.resolve_proposed_line(self.today, self.me, r, rn.title, node_id))

        # replying to a conclusion that waits on me declines it
        declined = []
        for p in parents:
            pn = conv.nodes[p]
            if pn.kind == "conclusion" and self.me not in pn.agreed_by and spec.kind != "aside":
                for r in conv.conclusion_roots(p):
                    if conv.nodes[r].status == "resolving":
                        declined.append((p, r))
        if declined and spec.decline:
            for p, r in declined:
                if r in resolves:
                    continue
                self._edit_node(r, {"status": "open"}, None, pending)
                log_lines.append(logfile.resolve_declined_line(self.today, self.me, r, conv.nodes[r].title, node_id))
        elif declined:
            warnings.append("Replying to a conclusion normally declines it; the branch is left as resolving")

        starts = conv.new_branch_starts(rnd, [(node_id, parents)])
        if len(starts) > conv.settings.fanout_cap:
            warnings.append(f"Round {rnd} would open {len(starts)} new branches ({', '.join(starts)}); the fan-out cap is {conv.settings.fanout_cap}")

        text = render_node(
            node_id=node_id,
            title=title,
            author=self.me,
            kind=spec.kind,
            parents=[(p, conv.nodes[p].title) for p in parents],
            status="open" if not parents else None,
            awaiting=awaiting,
            created=self.today,
            round_id=rnd,
            links={lt: [(x, conv.nodes[x].title) for x in ids] for lt, ids in links.items()},
            resolves=[(r, conv.nodes[r].title) for r in resolves],
            agreed_by=[self.me] if spec.kind == "conclusion" else [],
            tags=spec.tags,
            body=spec.body,
        )
        pf = parse_node_file(path, text)
        errors = [p.message for p in pf.problems if p.severity == "error"]
        if pf.node is None or errors:
            raise ActionError("internal error: the new node doesn't validate: " + "; ".join(errors))

        log_lines.append(logfile.manual_line(self.today, self.me, [node_id]))
        create = FileChange(path, "create", None, text.encode("utf-8"), [f"new {spec.kind} {node_id}"])
        changes = [create] + list(pending.values()) + [self._log_change(log_lines)]
        return ChangePlan("new-node", f"Write {node_id} {title}", changes, warnings, {"node_id": node_id, "round": rnd})

    # --------------------------------------------------------------- drafts

    def inbox_dir(self) -> str:
        return f"inbox/{self.me}"

    def draft_path(self, name: str) -> str:
        if not re.fullmatch(r"[^/\\]+\.md", name) or name.startswith("."):
            raise ActionError(f"bad draft name {name!r}")
        return f"{self.inbox_dir()}/{name}"

    def save_draft(self, text: str, title: str = "", name: str | None = None) -> ChangePlan:
        if name:
            path = self.draft_path(name)
            before = self._read(path)
            if before is None:
                raise ActionError(f"{path} no longer exists")
            old = before.decode("utf-8")
            split = split_frontmatter(old)
            if split is None:
                raise ActionError(f"{path} has no frontmatter")
            new = split.head + split.fm_text + split.close + "\n" + text
            return ChangePlan("save-draft", f"Save {name}", [FileChange(path, "modify", before, new.encode("utf-8"), ["draft text updated"])], [], {"name": name})
        short = safe_title(title) or safe_title(_first_line(text)) or "draft"
        stamp = self.now.strftime("%Y-%m-%d %H%M")
        base = f"{stamp} {short}"
        name = f"{base}.md"
        n = 2
        while self._read(self.draft_path(name)) is not None:
            name = f"{base} ({n}).md"
            n += 1
        path = self.draft_path(name)
        content = "---\n" f"author: {self.me}\n" f"created: {self.now.strftime('%Y-%m-%d %H:%M')}\n" "status: pending\n" "---\n\n" + text
        changes = [FileChange(path, "create", None, content.encode("utf-8"), ["new draft"])]
        exclude = self._exclude_change()
        if exclude is not None:
            changes.append(exclude)
        return ChangePlan("save-draft", f"Save draft {name}", changes, [], {"name": name})

    def _exclude_change(self) -> FileChange | None:
        """Keep inbox/ out of git: add it to .git/info/exclude (local, untracked)."""
        git_dir = self.root / ".git"
        if not git_dir.is_dir():
            return None
        path = ".git/info/exclude"
        before = self._read(path)
        text = before.decode("utf-8", errors="replace") if before is not None else ""
        if any(line.strip() in ("inbox/", "/inbox/", "inbox", "/inbox") for line in text.splitlines()):
            return None
        prefix = text if (not text or text.endswith("\n")) else text + "\n"
        after = prefix + "# convotree: pending drafts stay on this laptop\n/inbox/\n"
        return FileChange(path, "append" if before is not None else "create", before, after.encode("utf-8"), ["+ /inbox/ (drafts are never committed)"])

    def delete_draft(self, name: str) -> ChangePlan:
        path = self.draft_path(name)
        before = self._read(path)
        if before is None:
            raise ActionError(f"{path} no longer exists")
        return ChangePlan("delete-draft", f"Delete draft {name}", [FileChange(path, "delete", before, None, ["file deleted"])], ["The draft is deleted from disk. It was never committed, so git can't bring it back."], {"name": name})


# ---------------------------------------------------------------- rendering


def _link_text(node_id: str, title: str) -> str:
    clean = " ".join(title.replace("|", "/").replace("[", "(").replace("]", ")").split())
    return f"[[{node_id}|{clean}]]"


def _quoted(s: str) -> str:
    out = yaml_scalar(s)
    if not out.startswith('"'):
        out = '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return out


def render_node(*, node_id: str, title: str, author: str, kind: str, parents: list[tuple[str, str]], status: str | None, awaiting: str | None, created: dt.date, round_id: str, links: dict[str, list[tuple[str, str]]], resolves: list[tuple[str, str]], agreed_by: list[str], tags: list[str], body: str) -> str:
    """A new node file, keys in the schema's order, empty optional fields left out."""
    lines = ["---", f"id: {node_id}", f"title: {yaml_scalar(title)}", f"aliases: [{yaml_scalar(title)}]", f"author: {author}", f"kind: {kind}"]
    if len(parents) == 1:
        lines.append(f"parent: {_quoted(_link_text(*parents[0]))}")
    elif parents:
        lines.append("parent:")
        lines += [f"  - {_quoted(_link_text(*p))}" for p in parents]
    if status:
        lines.append(f"status: {status}")
    if awaiting:
        lines.append(f"awaiting: {awaiting}")
    lines.append(f"created: {created.isoformat()}")
    lines.append(f"round: {round_id}")
    lines.append("summary:")
    for lt in LINK_TYPES:
        items = resolves if lt == "resolves" else links.get(lt, [])
        if items:
            lines.append(f"{lt}:")
            lines += [f"  - {_quoted(_link_text(*x))}" for x in items]
    if agreed_by:
        lines.append(f"agreed_by: [{', '.join(agreed_by)}]")
    if tags:
        lines.append("tags: [" + ", ".join(yaml_scalar(t) for t in tags) + "]")
    lines.append("---")
    text_body = body.replace("\r\n", "\n").strip("\n")
    return "\n".join(lines) + "\n\n" + text_body + "\n"


def _field_summary(old: str, new: str) -> list[str]:
    a = split_frontmatter(old)
    b = split_frontmatter(new)
    ma = load_yaml(a.fm_text) or {} if a else {}
    mb = load_yaml(b.fm_text) or {} if b else {}
    out = []
    for k in list(ma) + [k for k in mb if k not in ma]:
        if ma.get(k) != mb.get(k):
            out.append(f"{k}: {_show(ma.get(k))} → {_show(mb.get(k))}")
    return out


def _show(v) -> str:
    if v is None:
        return "(blank)"
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v) + "]"
    return str(v)


def safe_title(text: str, limit: int = 60) -> str:
    s = "".join(" " if (c in WINDOWS_BAD or ord(c) < 32) else c for c in text)
    s = " ".join(s.split())
    s = s.lstrip("#>-* ").strip()
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0] or s[:limit]
    s = s.rstrip(". ")
    if s.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"(?i)(COM|LPT)\d", s):
        s = f"_{s}"
    return s


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line and not line.lower().startswith("replying to:"):
            return line
    return ""
