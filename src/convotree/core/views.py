"""JSON-ready payloads for each view, built from a Conversation.

Kept in the core (no web imports) so they can be unit-tested directly.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .model import LINK_TYPES
from .tree import Conversation


def jsonable(v: Any) -> Any:
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [jsonable(x) for x in v]
    return v


def _weeks(conv: Conversation, d: dt.date | None) -> int | None:
    return None if d is None else max(0, (conv.today - d).days // 7)


def brief(conv: Conversation, nid: str) -> dict:
    n = conv.nodes[nid]
    probs = conv.problems_for(nid)
    return {
        "id": nid,
        "title": n.title,
        "author": n.author,
        "kind": n.kind,
        "effective_kind": n.effective_kind,
        "status": n.status,
        "eff_status": conv.eff_status[nid],
        "created": n.created,
        "round": n.round,
        "summary": n.summary,
        "parents": conv.parents[nid],
        "dominant_parent": conv.dominant_parent.get(nid) or (conv.parents[nid][0] if conv.parents[nid] else None),
        "children": conv.children.get(nid, []),
        "branch_root": conv.branch_root_of[nid],
        "open_leaf": conv.is_open_leaf(nid),
        "unread": conv.is_new(nid),
        "unattached": nid in conv.unattached,
        "awaiting": n.awaiting,
        "answered": conv.is_answered(nid) if n.kind == "question" else None,
        "agreed_by": n.agreed_by,
        "problem": "error" if any(p.severity == "error" for p in probs) else ("warning" if probs else None),
    }


def edges(conv: Conversation) -> list[dict]:
    out = []
    for nid, ps in conv.parents.items():
        for p in ps:
            out.append({"source": p, "target": nid, "type": "parent", "dominant": conv.dominant_parent.get(nid) == p or len(ps) == 1})
    for nid, links in conv.links_out.items():
        for target, lt in links:
            if lt in LINK_TYPES:
                out.append({"source": nid, "target": target, "type": lt})
    return out


def _sorted_roots(conv: Conversation) -> list[str]:
    roots = conv.top_roots
    return sorted(roots, key=lambda r: (conv.last_activity(r) or dt.date.min, r), reverse=True)


def tree_payload(conv: Conversation) -> dict:
    return jsonable(
        {
            "nodes": {nid: brief(conv, nid) for nid in conv.nodes},
            "top_roots": _sorted_roots(conv),
            "last_activity": {r: conv.last_activity(r) for r in conv.top_roots},
            "edges": edges(conv),
            "frontier": conv.frontier(),
        }
    )


def problems_payload(conv: Conversation) -> list[dict]:
    out = []
    for p in conv.problems:
        d = p.to_dict()
        if p.node_id and p.node_id in conv.nodes:
            d["title"] = conv.nodes[p.node_id].title
            d["author"] = conv.nodes[p.node_id].author
        out.append(d)
    out.sort(key=lambda d: (d["severity"] != "error", d["path"]))
    return out


def home_payload(conv: Conversation) -> dict:
    me, them = conv.settings.me, conv.settings.them

    def with_age(nid: str) -> dict:
        b = brief(conv, nid)
        b["age_weeks"] = _weeks(conv, conv.nodes[nid].created)
        b["branch_title"] = conv.nodes[conv.branch_root_of[nid]].title
        return b

    groups: dict[str, list[str]] = {}
    for nid in conv.new_since_seen():
        groups.setdefault(conv.branch_root_of[nid], []).append(nid)
    new_groups = []
    for root, ids in groups.items():
        path = conv.ancestors(root)
        new_groups.append(
            {
                "root": brief(conv, root),
                "top_root": brief(conv, path[0]),
                "nodes": [with_age(i) for i in ids],
                "newest": max((conv.nodes[i].created for i in ids if conv.nodes[i].created), default=None),
            }
        )
    new_groups.sort(key=lambda g: (g["newest"] or dt.date.min, g["root"]["id"]), reverse=True)

    concl = []
    for cid in conv.conclusions_awaiting(me):
        b = with_age(cid)
        b["roots"] = [brief(conv, r) for r in conv.conclusion_roots(cid)]
        concl.append(b)

    history = conv.frontier_history(5)
    frontier = conv.frontier()
    by_status: dict[str, int] = {}
    for r in conv.branch_roots:
        by_status[conv.eff_status[r]] = by_status.get(conv.eff_status[r], 0) + 1
    state = conv.snapshot.states.get(me)
    return jsonable(
        {
            "me": me,
            "them": them,
            "today": conv.today,
            "last_caught_up": state.last_caught_up if state else None,
            "last_round_seen": conv.last_round_seen(),
            "awaiting_me": [with_age(i) for i in conv.awaiting(me)],
            "awaiting_them": [with_age(i) for i in conv.awaiting(them)],
            "conclusions_awaiting_me": concl,
            "conclusions_awaiting_them": [with_age(i) for i in conv.conclusions_awaiting(them)],
            "new_since_seen": {"count": sum(len(g["nodes"]) for g in new_groups), "rounds": conv.rounds_after_seen(), "groups": new_groups},
            "frontier": {"size": len(frontier), "history": history, "leaves": [with_age(i) for i in frontier]},
            "dormant": [{**brief(conv, d["root"]), "last_activity": d["last_activity"], "weeks": d["weeks"]} for d in conv.dormant()],
            "problems": problems_payload(conv),
            "stats": {"nodes": len(conv.nodes), "branches": by_status, "dormant_weeks": conv.settings.dormant_weeks},
        }
    )


def _display_meta(meta: dict) -> list[list[Any]]:
    return [[k, jsonable(v)] for k, v in meta.items()]


def node_payload(conv: Conversation, nid: str) -> dict:
    n = conv.nodes[nid]
    me, them = conv.settings.me, conv.settings.them
    links_out = [{"type": lt, "node": brief(conv, t)} for t, lt in conv.links_out.get(nid, [])]
    # links whose targets don't exist, so they still show (as broken) in the view
    for lt in LINK_TYPES:
        for link in n.links.get(lt, []):
            if link.target not in conv.nodes:
                links_out.append({"type": lt, "missing": link.target, "display": link.display})
    backlinks = [{"type": lt, "node": brief(conv, s)} for s, lt in conv.backlinks.get(nid, [])]
    missing_parents = []
    for p in n.parents:
        if p.target not in conv.nodes:
            hint = conv.parent_suggestions.get(nid, {}).get(p.target)
            missing_parents.append({"id": p.target, "display": p.display, "suggest": brief(conv, hint) if hint else None})

    actions: dict[str, Any] = {}
    if n.status == "parked":
        actions["unpark"] = True
    elif n.status not in ("resolving", "resolved") and n.kind != "conclusion":
        actions["park"] = True
    if n.kind == "conclusion" and me not in n.agreed_by and conv.conclusion_roots(nid):
        actions["agree"] = True
    root = conv.branch_root_of[nid]
    payload = {
        **brief(conv, nid),
        "path": n.path,
        "body": n.body,
        "meta": _display_meta(n.meta),
        "raw": n.raw,
        "summary_by": n.summary_by,
        "parked_by": n.parked_by,
        "parked_on": n.parked_on,
        "tags": n.tags,
        "parent_nodes": [brief(conv, p) for p in conv.parents[nid]],
        "missing_parents": missing_parents,
        "child_nodes": [brief(conv, c) for c in conv.children.get(nid, [])],
        "links_out": links_out,
        "backlinks": backlinks,
        "ancestors": [brief(conv, a) for a in conv.ancestors(nid)[:-1]],
        "problems": [p.to_dict() for p in conv.problems_for(nid)],
        "actions": actions,
        "branch_root_node": brief(conv, root),
        "has_digest": root in conv.snapshot.digests,
        "conclusion_roots": [brief(conv, r) for r in conv.conclusion_roots(nid)] if n.kind == "conclusion" else [],
        "me": me,
        "them": them,
    }
    return jsonable(payload)


def _subtree_nested(conv: Conversation, nid: str, via: str | None, seen: set[str], depth: int = 0) -> dict:
    b = brief(conv, nid)
    b["summary"] = conv.nodes[nid].summary
    ps = conv.parents[nid]
    # a synthesis is expanded under its dominant parent only; elsewhere it's a reference
    dominant = conv.dominant_parent.get(nid) or (ps[0] if ps else None)
    if via is not None and len(ps) > 1 and via != dominant:
        b["ref"] = True
        b["children_tree"] = []
        return b
    if nid in seen:
        b["ref"] = True
        b["children_tree"] = []
        return b
    seen.add(nid)
    b["children_tree"] = [_subtree_nested(conv, c, nid, seen, depth + 1) for c in conv.children.get(nid, [])]
    return b


def branch_payload(conv: Conversation, nid: str) -> dict:
    root = conv.branch_root_of[nid]
    ancestors = conv.ancestors(nid)
    sub = conv.subtree(nid)
    transcript_ids = list(dict.fromkeys(ancestors + sub))
    transcript_ids.sort(key=lambda i: (conv.nodes[i].created or dt.date.max, i))
    digest = conv.digest_info(root)
    return jsonable(
        {
            "focus": brief(conv, nid),
            "branch_root": brief(conv, root),
            "ancestors": [{**brief(conv, a), "summary": conv.nodes[a].summary} for a in ancestors[:-1]],
            "tree": _subtree_nested(conv, nid, None, set()),
            "subtree_size": len(sub),
            "open_leaves": [i for i in sub if conv.is_open_leaf(i)],
            "digest": digest,
            "transcript": [{**brief(conv, i), "body": conv.nodes[i].body, "in_subtree": i in sub} for i in transcript_ids],
            "last_activity": conv.last_activity(nid),
        }
    )
