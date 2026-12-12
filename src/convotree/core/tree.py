"""The conversation graph and everything computed from it.

Rules that the schema leaves open are decided here and listed in CLAUDE.md
under "Schema decisions":

* Effective status with two parents: the most active of the parents' chains
  wins, in the order open > resolving > parked > resolved. The parent that
  supplies it is the node's *dominant* parent, which also decides the node's
  branch root and its place on ancestor paths.
* A missing or invalid `kind` counts as `point` for frontier maths.
* A node whose parents all fail to resolve is *unattached*: it is treated
  as its own branch root with effective status open, and is flagged.
* Open leaf: kind point/question/answer, effective status open, no children
  other than asides, and (for a question) not answered by an `answers` link.
* Awaiting X: an unanswered question awaiting X whose effective status is
  open or resolving.
* Dormant: an open branch root whose newest node with open effective status
  is at least `dormant_weeks` old. Only the topmost dormant root of a chain
  is listed.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from dataclasses import dataclass

from .logfile import frontier_history
from .model import LINK_TYPES, Node, Problem
from .parse import ID_RE
from .repo import Snapshot
from .rounds import is_later, parse_round, round_key

STATUS_PRECEDENCE = {"open": 0, "resolving": 1, "parked": 2, "resolved": 3}
LEAF_KINDS = ("point", "question", "answer")
_STATUS_EVENTS = ("park", "unpark", "resolve PROPOSED", "resolve AGREED", "resolve DECLINED")


@dataclass
class Settings:
    me: str
    them: str
    dormant_weeks: int = 8
    fanout_cap: int = 2
    digest_threshold: int = 3

    @property
    def people(self) -> tuple[str, str]:
        return (self.me, self.them)


def _date_key(d: dt.date | None) -> dt.date:
    return d or dt.date.max


class Conversation:
    def __init__(self, snapshot: Snapshot, settings: Settings, today: dt.date | None = None):
        self.snapshot = snapshot
        self.settings = settings
        self.today = today or dt.date.today()
        self.problems: list[Problem] = list(snapshot.problems)
        self.nodes: dict[str, Node] = {}
        self._extra: dict[str, list[Problem]] = defaultdict(list)  # cross-node problems per id

        for pf in sorted(snapshot.node_files, key=lambda f: f.path):
            self.problems.extend(pf.problems)
            n = pf.node
            if n is None:
                continue
            if n.id in self.nodes:
                self.problems.append(
                    Problem(n.path, "error", f"id {n.id} is already used by {self.nodes[n.id].path}; this file is ignored until one is renamed", n.id)
                )
                continue
            self.nodes[n.id] = n

        self._link_graph()
        self._break_cycles()
        self._compute_status()
        self._compute_links()
        self._check_people()
        self._branch_groups()

    # ------------------------------------------------------------------ build

    def _problem(self, node: Node, severity: str, message: str) -> None:
        p = Problem(node.path, severity, message, node.id)
        self.problems.append(p)
        self._extra[node.id].append(p)

    def _link_graph(self) -> None:
        self.parents: dict[str, list[str]] = {}
        self.children: dict[str, list[str]] = defaultdict(list)
        self.unattached: set[str] = set()
        by_title: dict[str, str] = {}
        for n in self.nodes.values():
            by_title.setdefault(n.title.strip().lower(), n.id)
        self.parent_suggestions: dict[str, dict[str, str]] = defaultdict(dict)
        for n in self.nodes.values():
            resolved = []
            for p in n.parents:
                if p.target in self.nodes:
                    resolved.append(p.target)
                else:
                    hint = by_title.get((p.display or "").strip().lower())
                    if hint and hint != n.id:
                        self.parent_suggestions[n.id][p.target] = hint
                        self._problem(n, "error", f"parent [[{p.target}]] doesn't exist (its title matches {hint}; a typo?)")
                    else:
                        self._problem(n, "error", f"parent [[{p.target}]] doesn't exist")
            self.parents[n.id] = resolved
            if n.parents and not resolved:
                self.unattached.add(n.id)
            for p in resolved:
                self.children[p].append(n.id)
        self._sort_children()

    def _sort_children(self) -> None:
        for k in self.children:
            self.children[k].sort(key=lambda c: (_date_key(self.nodes[c].created), c))

    def _break_cycles(self) -> None:
        white, gray, black = 0, 1, 2
        color: dict[str, int] = {}
        broken = False
        for start in sorted(self.nodes):
            if color.get(start, white) != white:
                continue
            color[start] = gray
            stack = [(start, iter(list(self.parents[start])))]
            while stack:
                u, it = stack[-1]
                advanced = False
                for p in it:
                    c = color.get(p, white)
                    if c == white:
                        color[p] = gray
                        stack.append((p, iter(list(self.parents[p]))))
                        advanced = True
                        break
                    if c == gray:
                        self.parents[u].remove(p)
                        self.children[p].remove(u)
                        broken = True
                        self._problem(self.nodes[u], "error", f"parent [[{p}]] makes a loop ({p} descends from {u}); that parent is ignored")
                        if not self.parents[u]:
                            self.unattached.add(u)
                if not advanced:
                    color[u] = black
                    stack.pop()
        if broken:
            self._sort_children()

    def _compute_status(self) -> None:
        eff: dict[str, str] = {}
        dom: dict[str, str | None] = {}  # dominant parent
        root: dict[str, str] = {}
        for start in self.nodes:
            stack = [start]
            while stack:
                u = stack[-1]
                if u in eff:
                    stack.pop()
                    continue
                n = self.nodes[u]
                ps = self.parents[u]
                if n.status is None:
                    pending = [p for p in ps if p not in eff]
                    if pending:
                        stack.extend(pending)
                        continue
                stack.pop()
                if n.status is not None:
                    eff[u], dom[u], root[u] = n.status, None, u
                elif not ps:
                    eff[u], dom[u], root[u] = "open", None, u
                else:
                    best = min(ps, key=lambda p: (STATUS_PRECEDENCE[eff[p]], ps.index(p)))
                    eff[u], dom[u], root[u] = eff[best], best, root[best]
        # dominant parent for status-bearing non-root nodes, once every eff is known
        for u, n in self.nodes.items():
            ps = self.parents[u]
            if n.status is not None and ps:
                dom[u] = min(ps, key=lambda p: (STATUS_PRECEDENCE[eff[p]], ps.index(p)))
        self.eff_status = eff
        self.dominant_parent = dom
        self.branch_root_of = root

    def _compute_links(self) -> None:
        self.backlinks: dict[str, list[tuple[str, str]]] = defaultdict(list)
        self.links_out: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for n in self.nodes.values():
            for lt in LINK_TYPES:
                for link in n.links.get(lt, []):
                    if link.target == n.id:
                        self._problem(n, "warning", f"{lt} links to the node itself")
                        continue
                    if link.target in self.nodes:
                        self.backlinks[link.target].append((n.id, lt))
                        self.links_out[n.id].append((link.target, lt))
                    else:
                        self._problem(n, "error", f"{lt}: [[{link.target}]] doesn't exist")
            seen: set[str] = set()
            for link in n.body_links:
                if link.target in seen or link.target == n.id:
                    continue
                seen.add(link.target)
                if link.target in self.nodes:
                    self.backlinks[link.target].append((n.id, "mention"))
                    self.links_out[n.id].append((link.target, "mention"))
                elif ID_RE.match(link.target):
                    self._problem(n, "warning", f"the body links to [[{link.target}]], which doesn't exist")
        for k in self.backlinks:
            self.backlinks[k].sort(key=lambda s: (_date_key(self.nodes[s[0]].created), s[0]))

    def _check_people(self) -> None:
        people = set(self.settings.people)
        for n in self.nodes.values():
            if n.author and n.author not in people:
                self._problem(n, "warning", f"author {n.author!r} is neither me ({self.settings.me}) nor them ({self.settings.them}); check config.toml")
            if n.awaiting and n.awaiting not in people:
                self._problem(n, "warning", f"awaiting {n.awaiting!r} is not one of the participants")
            for a in n.agreed_by:
                if a not in people:
                    self._problem(n, "warning", f"agreed_by has {a!r}, who is not a participant")
        for root_id, d in self.snapshot.digests.items():
            if root_id not in self.nodes:
                self.problems.append(Problem(d.path, "warning", f"digest for {root_id}, which isn't a node"))

    def _branch_groups(self) -> None:
        members: dict[str, list[str]] = defaultdict(list)
        for nid, r in self.branch_root_of.items():
            members[r].append(nid)
        for r in members:
            members[r].sort(key=lambda c: (_date_key(self.nodes[c].created), c))
        self.members = members

    # ---------------------------------------------------------------- queries

    def problems_for(self, node_id: str) -> list[Problem]:
        n = self.nodes.get(node_id)
        if n is None:
            return []
        return list(n.problems) + list(self._extra.get(node_id, []))

    @property
    def top_roots(self) -> list[str]:
        """Nodes with no resolved parent: true roots plus unattached nodes."""
        return [nid for nid in self.nodes if not self.parents[nid]]

    @property
    def branch_roots(self) -> list[str]:
        return list(self.members.keys())

    def subtree(self, node_id: str) -> list[str]:
        """node_id and every descendant (each once), in breadth-first order."""
        out, seen, queue = [], {node_id}, [node_id]
        while queue:
            u = queue.pop(0)
            out.append(u)
            for c in self.children.get(u, []):
                if c not in seen:
                    seen.add(c)
                    queue.append(c)
        return out

    def ancestors(self, node_id: str) -> list[str]:
        """Path from the top-level root down to node_id, following dominant parents."""
        path = [node_id]
        seen = {node_id}
        u = node_id
        while True:
            ps = self.parents.get(u) or []
            if not ps:
                break
            p = self.dominant_parent.get(u) or ps[0]
            if p in seen:
                break
            path.append(p)
            seen.add(p)
            u = p
        return list(reversed(path))

    def depth(self, node_id: str) -> int:
        return len(self.ancestors(node_id)) - 1

    def last_activity(self, node_id: str) -> dt.date | None:
        dates = [self.nodes[n].created for n in self.subtree(node_id) if self.nodes[n].created]
        return max(dates) if dates else None

    def branch_last_activity(self, root_id: str) -> dt.date | None:
        dates = [self.nodes[n].created for n in self.members.get(root_id, []) if self.nodes[n].created]
        return max(dates) if dates else None

    def answered_via_link(self, node_id: str) -> list[str]:
        return [src for src, lt in self.backlinks.get(node_id, []) if lt == "answers"]

    def answer_children(self, node_id: str) -> list[str]:
        return [c for c in self.children.get(node_id, []) if self.nodes[c].kind == "answer"]

    def is_answered(self, node_id: str) -> bool:
        return bool(self.answer_children(node_id) or self.answered_via_link(node_id))

    def is_open_leaf(self, node_id: str) -> bool:
        n = self.nodes[node_id]
        if n.effective_kind not in LEAF_KINDS:
            return False
        if self.eff_status[node_id] != "open":
            return False
        if any(self.nodes[c].kind != "aside" for c in self.children.get(node_id, [])):
            return False
        if n.effective_kind == "question" and self.answered_via_link(node_id):
            return False
        return True

    def frontier(self) -> list[str]:
        return sorted((nid for nid in self.nodes if self.is_open_leaf(nid)), key=lambda c: (_date_key(self.nodes[c].created), c))

    def awaiting(self, person: str) -> list[str]:
        out = []
        for n in self.nodes.values():
            if n.kind != "question" or n.awaiting != person:
                continue
            if self.is_answered(n.id):
                continue
            if self.eff_status[n.id] not in ("open", "resolving"):
                continue
            out.append(n.id)
        return sorted(out, key=lambda c: (_date_key(self.nodes[c].created), c))

    def conclusion_roots(self, conclusion_id: str) -> list[str]:
        """The branch roots a conclusion resolves: its `resolves` links, or its
        own branch's root if it names none."""
        n = self.nodes[conclusion_id]
        roots = [link.target for link in n.links.get("resolves", []) if link.target in self.nodes]
        if not roots:
            r = self.branch_root_of.get(conclusion_id)
            if r and r != conclusion_id:
                roots = [r]
        return roots

    def conclusions_awaiting(self, person: str) -> list[str]:
        out = []
        for n in self.nodes.values():
            if n.kind != "conclusion" or person in n.agreed_by:
                continue
            roots = self.conclusion_roots(n.id)
            if roots and any(self.nodes[r].status == "resolving" for r in roots):
                out.append(n.id)
        return sorted(out, key=lambda c: (_date_key(self.nodes[c].created), c))

    def last_round_seen(self) -> str | None:
        st = self.snapshot.states.get(self.settings.me)
        return st.last_round_seen if st else None

    def is_new(self, node_id: str) -> bool:
        n = self.nodes[node_id]
        if n.author != self.settings.them:
            return False
        ref = self.last_round_seen()
        if round_key(n.round) is not None:
            return is_later(n.round, ref)
        # unreadable round: fall back to the created date
        rr = parse_round(ref)
        if rr is None:
            return True
        return bool(n.created and n.created > rr.date)

    def new_since_seen(self) -> list[str]:
        return sorted((nid for nid in self.nodes if self.is_new(nid)), key=lambda c: (_date_key(self.nodes[c].created), c))

    def rounds_after_seen(self) -> list[str]:
        rounds = {self.nodes[n].round for n in self.new_since_seen() if self.nodes[n].round}
        return sorted(rounds, key=lambda r: (round_key(r) or (dt.date.min, 0), r))

    def latest_round_of(self, person: str) -> str | None:
        best = None
        for n in self.nodes.values():
            if n.author == person and round_key(n.round) is not None:
                if best is None or round_key(n.round) > round_key(best):
                    best = n.round
        return best

    def dormant(self) -> list[dict]:
        threshold = dt.timedelta(weeks=self.settings.dormant_weeks)
        candidates: dict[str, dt.date] = {}
        for r in self.branch_roots:
            if self.eff_status[r] != "open":
                continue
            dates = [self.nodes[n].created for n in self.subtree(r) if self.eff_status[n] == "open" and self.nodes[n].created]
            if not dates:
                continue
            last = max(dates)
            if self.today - last >= threshold:
                candidates[r] = last
        out = []
        for r, last in candidates.items():
            if any(a in candidates for a in self.ancestors(r)[:-1]):
                continue
            out.append({"root": r, "last_activity": last, "weeks": (self.today - last).days // 7})
        return sorted(out, key=lambda d: d["last_activity"])

    def frontier_history(self, last: int = 5) -> list[dict]:
        return frontier_history(self.snapshot.log_entries, last)

    def next_id(self, person: str) -> str:
        best = 0
        pat = re.compile(rf"^{re.escape(person)}-(\d+)$")
        names = set(self.nodes) | {p.rsplit("/", 1)[-1][:-3] for p in self.snapshot.node_file_paths if p.endswith(".md")}
        for name in names:
            m = pat.match(name)
            if m:
                best = max(best, int(m.group(1)))
        return f"{person}-{best + 1:04d}"

    def new_branch_starts(self, round_id: str, extra: list[tuple[str | None, list[str]]] | None = None) -> list[str]:
        """Nodes in `round_id` that open a new branch: new roots, and replies to
        a node that already had another (non-aside) child. `extra` adds
        not-yet-written nodes as (label, parent ids)."""
        def opens_branch(label: str, ps: list[str], created: dt.date | None, is_new: bool) -> bool:
            if not ps:
                return True
            mine = (_date_key(created), label)
            for p in ps:
                for c in self.children.get(p, []):
                    if c == label or self.nodes[c].kind == "aside":
                        continue
                    if is_new or (_date_key(self.nodes[c].created), c) < mine:
                        return True
            return False

        out = []
        for n in sorted(self.nodes.values(), key=lambda n: n.id):
            if n.round == round_id and n.kind != "aside" and opens_branch(n.id, self.parents[n.id], n.created, False):
                out.append(n.id)
        for label, ps in extra or []:
            if opens_branch(label or "(new)", ps, self.today, True):
                out.append(label or "(new)")
        return out

    # ---------------------------------------------------------------- digests

    def digest_info(self, root_id: str) -> dict | None:
        d = self.snapshot.digests.get(root_id)
        if d is None:
            return None
        members = set(self.members.get(root_id, [root_id]))
        if d.last_activity_date is None:
            return {"path": d.path, "body": d.body, "last_activity": None, "round": d.last_activity_round, "stale": None, "reasons": ["no Last activity date found in the digest"]}
        reasons = []
        newer = sorted(m for m in members if self.nodes[m].created and self.nodes[m].created > d.last_activity_date)
        if newer:
            reasons.append(f"{len(newer)} node(s) added since {d.last_activity_date.isoformat()}: " + ", ".join(newer))
        for e in self.snapshot.log_entries:
            if e.event in _STATUS_EVENTS and e.date and e.date > d.last_activity_date and e.fields:
                target = e.fields[0].split(" ", 1)[0]
                if target in members:
                    reasons.append(f"{e.event} {target} on {e.date.isoformat()}")
        return {
            "path": d.path,
            "body": d.body,
            "last_activity": d.last_activity_date,
            "round": d.last_activity_round,
            "stale": bool(reasons),
            "reasons": reasons,
            "newer_nodes": newer,
        }
