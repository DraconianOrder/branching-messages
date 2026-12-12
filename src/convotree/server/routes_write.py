"""Write endpoints: preview a change plan, then apply it by token.

Nothing is written by a preview. Applying re-checks that every file is
still exactly what the plan was built from.
"""

from __future__ import annotations

import secrets
import threading
import time
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .. import gitops
from ..core.actions import ActionError, Actions, ChangePlan, NewNodeSpec, NotAllowed, PlanConflict, apply_plan
from ..core.parse import load_yaml, split_frontmatter

PLAN_TTL = 30 * 60


class IdBody(BaseModel):
    id: str


class NewNodeBody(BaseModel):
    title: str
    kind: str
    body: str
    parents: list[str] = Field(default_factory=list)
    links: dict[str, list[str]] = Field(default_factory=dict)
    resolves: list[str] | None = None
    round: str | None = None
    decline: bool = True
    tags: list[str] = Field(default_factory=list)


class DraftBody(BaseModel):
    text: str
    title: str = ""


class DraftUpdate(BaseModel):
    text: str


class PlanStore:
    def __init__(self) -> None:
        self._plans: dict[str, tuple[float, ChangePlan]] = {}
        self._lock = threading.Lock()

    def put(self, plan: ChangePlan) -> str:
        token = secrets.token_urlsafe(16)
        now = time.monotonic()
        with self._lock:
            for k, (t, _) in list(self._plans.items()):
                if now - t > PLAN_TTL:
                    del self._plans[k]
            self._plans[token] = (now, plan)
        return token

    def pop(self, token: str) -> ChangePlan | None:
        with self._lock:
            item = self._plans.pop(token, None)
        if item is None or time.monotonic() - item[0] > PLAN_TTL:
            return None
        return item[1]


def register(app: FastAPI, state) -> None:
    plans = PlanStore()
    app.state.plans = plans

    def actions() -> Actions:
        conv = state.conversation()
        return Actions(conv, state.root, state.now(), is_pushed=gitops.is_pushed_fn(state.root))

    def preview(build) -> dict[str, Any]:
        try:
            plan = build(actions())
        except ActionError as e:
            raise HTTPException(400, str(e)) from e
        return {"token": plans.put(plan), **plan.to_dict()}

    def apply_now(plan: ChangePlan) -> dict[str, Any]:
        try:
            apply_plan(state.root, plan, state.config.me)
        except PlanConflict as e:
            raise HTTPException(409, f"{e}. Nothing was written; look again and retry.") from e
        except NotAllowed as e:
            raise HTTPException(403, f"Refused: {e}") from e
        return {"ok": True, "result": plan.result, "files": [c.path for c in plan.changes]}

    # ---------------------------------------------------------- previews

    @app.post("/api/actions/park/preview")
    def park(body: IdBody):
        return preview(lambda a: a.park(body.id))

    @app.post("/api/actions/unpark/preview")
    def unpark(body: IdBody):
        return preview(lambda a: a.unpark(body.id))

    @app.post("/api/actions/agree/preview")
    def agree(body: IdBody):
        return preview(lambda a: a.agree(body.id))

    @app.post("/api/actions/mark-seen/preview")
    def mark_seen():
        return preview(lambda a: a.mark_seen())

    @app.post("/api/actions/new-node/preview")
    def new_node(body: NewNodeBody):
        spec = NewNodeSpec(**body.model_dump())
        return preview(lambda a: a.new_node(spec))

    @app.post("/api/plans/{token}/apply")
    def apply(token: str):
        plan = plans.pop(token)
        if plan is None:
            raise HTTPException(410, "This preview has expired. Prepare it again.")
        return apply_now(plan)

    # -------------------------------------------------- hand-written form

    @app.get("/api/write/context")
    def write_context():
        a = actions()
        conv = a.conv
        rnd = a.default_round()
        return {
            "next_id": conv.next_id(state.config.me),
            "round": rnd,
            "today": state.today().isoformat(),
            "me": state.config.me,
            "them": state.config.them,
            "fanout_cap": state.config.fanout_cap,
            "round_branches": conv.new_branch_starts(rnd),
        }

    # ------------------------------------------------------------ drafts

    def inbox_dir():
        return state.root / "inbox" / state.config.me

    @app.get("/api/drafts")
    def list_drafts():
        d = inbox_dir()
        out = []
        if d.is_dir():
            for p in sorted(d.glob("*.md"), reverse=True):
                text = p.read_text(encoding="utf-8", errors="replace")
                split = split_frontmatter(text)
                meta: dict[str, Any] = {}
                if split:
                    try:
                        m = load_yaml(split.fm_text)
                        meta = m if isinstance(m, dict) else {}
                    except Exception:  # noqa: BLE001 - a broken draft still lists
                        meta = {}
                body = split.body.lstrip("\r\n") if split else text
                out.append(
                    {
                        "name": p.name,
                        "created": str(meta.get("created") or ""),
                        "status": str(meta.get("status") or ""),
                        "author": str(meta.get("author") or ""),
                        "preview": " ".join(body.split())[:220],
                        "words": len(body.split()),
                    }
                )
        return {"dir": f"inbox/{state.config.me}", "drafts": out}

    @app.get("/api/drafts/{name}")
    def get_draft(name: str):
        a = actions()
        try:
            path = a.draft_path(name)
        except ActionError as e:
            raise HTTPException(400, str(e)) from e
        p = state.root / path
        if not p.is_file():
            raise HTTPException(404, f"no draft {name}")
        text = p.read_text(encoding="utf-8", errors="replace")
        split = split_frontmatter(text)
        body = split.body[1:] if split and split.body.startswith("\n") else (split.body if split else text)
        return {"name": name, "text": body, "path": path}

    @app.post("/api/drafts")
    def create_draft(body: DraftBody):
        try:
            plan = actions().save_draft(body.text, body.title)
        except ActionError as e:
            raise HTTPException(400, str(e)) from e
        return apply_now(plan)

    @app.put("/api/drafts/{name}")
    def update_draft(name: str, body: DraftUpdate):
        try:
            plan = actions().save_draft(body.text, name=name)
        except ActionError as e:
            raise HTTPException(400, str(e)) from e
        return apply_now(plan)

    @app.post("/api/drafts/{name}/delete/preview")
    def delete_draft(name: str):
        return preview(lambda a: a.delete_draft(name))
