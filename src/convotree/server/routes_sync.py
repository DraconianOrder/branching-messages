"""Sync: git status, pull (fast-forward only), commit and push, qmd embed.

Long commands run as jobs whose output streams to the UI over server-sent
events. Only one job runs at a time. A commit stages exactly the files the
user confirmed (by pathspec), never anything that appeared afterwards.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from .. import gitops
from ..core.logfile import LINE_RE

PUSH_REJECTED = re.compile(r"\[rejected\]|non-fast-forward|fetch first|failed to push", re.IGNORECASE)


class CommitBody(BaseModel):
    token: str
    message: str


def parse_status(out: str) -> dict[str, Any]:
    """Parse `git status --porcelain=v1 -z -b`."""
    parts = out.split("\0")
    info: dict[str, Any] = {"branch": None, "upstream": None, "ahead": 0, "behind": 0, "files": []}
    i = 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if not entry:
            continue
        if entry.startswith("## "):
            head = entry[3:]
            for prefix in ("No commits yet on ", "Initial commit on "):
                if head.startswith(prefix):
                    head = head[len(prefix) :]
            m = re.match(r"^(.*?)(?:\.\.\.(\S+))?(?: \[(.*)\])?$", head)
            if m:
                info["branch"] = m.group(1)
                info["upstream"] = m.group(2)
                for part in (m.group(3) or "").split(", "):
                    if part.startswith("ahead "):
                        info["ahead"] = int(part[6:])
                    elif part.startswith("behind "):
                        info["behind"] = int(part[7:])
            continue
        xy, path = entry[:2], entry[3:]
        orig = None
        if xy[0] in "RC":
            orig = parts[i]
            i += 1
        info["files"].append({"xy": xy, "path": path, "orig": orig})
    return info


def describe(xy: str) -> str:
    if xy == "??":
        return "new"
    if "D" in xy:
        return "deleted"
    if "R" in xy:
        return "renamed"
    if "A" in xy:
        return "new"
    if "U" in xy or xy in ("AA", "DD"):
        return "conflict"
    return "modified"


def group_of(path: str, me: str, them: str) -> str:
    if path in ("index.md",) or path.startswith("digests/"):
        return "derived"
    m = re.match(r"^nodes/([a-z]{2})-\d+\.md$", path)
    if m:
        return "mine" if m.group(1) == me else ("theirs" if m.group(1) == them else "shared")
    for who, group in ((me, "mine"), (them, "theirs")):
        if path.startswith(f"raw/{who}/") or path == f"state/{who}.md" or path.startswith(f"inbox/{who}/"):
            return group
    return "shared"


def register(app: FastAPI, state) -> None:
    jobs: dict[str, gitops.Job] = {}
    running = threading.Lock()
    previews: dict[str, list[dict[str, Any]]] = {}
    root: Path = state.root
    me, them = state.config.me, state.config.them

    def status() -> dict[str, Any]:
        if gitops.git_exe() is None:
            return {"git": False, "qmd": gitops.qmd_exe() is not None, "repo": False, "error": "git isn't installed or isn't on PATH."}
        if not gitops.is_repo(root):
            return {"git": True, "qmd": gitops.qmd_exe() is not None, "repo": False, "error": f"{root} isn't a git repository."}
        r = gitops.run_git(root, "status", "--porcelain=v1", "-z", "-b", "--untracked-files=all")
        if r.returncode != 0:
            return {"git": True, "qmd": gitops.qmd_exe() is not None, "repo": True, "error": r.stderr.strip() or "git status failed"}
        info = parse_status(r.stdout)
        files = [
            {**f, "change": describe(f["xy"]), "group": group_of(f["path"], me, them)}
            for f in info["files"]
        ]
        groups: dict[str, list[dict[str, Any]]] = {"mine": [], "theirs": [], "derived": [], "shared": []}
        for f in files:
            groups[f["group"]].append(f)
        return {
            "git": True,
            "qmd": gitops.qmd_exe() is not None,
            "repo": True,
            "branch": info["branch"],
            "upstream": info["upstream"],
            "ahead": info["ahead"],
            "behind": info["behind"],
            "files": files,
            "groups": groups,
            "conflicts": [f["path"] for f in files if f["change"] == "conflict"],
            "running": running.locked(),
        }

    def start(title: str, work) -> dict[str, Any]:
        if not running.acquire(blocking=False):
            raise HTTPException(409, "Another git command is still running. Wait for it to finish.")
        job = gitops.Job(title)
        job_id = secrets.token_urlsafe(8)
        jobs[job_id] = job
        if len(jobs) > 20:
            for k in list(jobs)[:-20]:
                jobs.pop(k, None)

        def run():
            try:
                work(job)
            except Exception as e:  # noqa: BLE001 - report anything to the UI
                job.emit(f"error: {e}")
                job.finish(False)
            finally:
                if not job.done:
                    job.finish(False)
                running.release()

        threading.Thread(target=run, daemon=True).start()
        return {"job": job_id, "title": title}

    def embed(job: gitops.Job) -> None:
        exe = gitops.qmd_exe()
        if exe is None:
            job.emit("")
            job.emit("→ qmd isn't installed, so the search index wasn't updated. Duplicate search in Claude will miss the newest nodes.")
            job.emit("→ Install it with: npm install -g @tobilu/qmd")
            job.result["qmd_missing"] = True
            return
        code = gitops.stream_command(job, [exe, "embed"], root, label="qmd embed")
        if code != 0:
            job.emit(f"→ qmd embed exited with {code}; the git step above still succeeded.")
            job.result["qmd_failed"] = True

    # ------------------------------------------------------------- read

    @app.get("/api/sync/status")
    def sync_status():
        return status()

    @app.get("/api/sync/commit-preview")
    def commit_preview():
        st = status()
        if not st.get("repo"):
            raise HTTPException(400, st.get("error") or "not a git repository")
        if st["conflicts"]:
            raise HTTPException(409, "There are unresolved conflicts: " + ", ".join(st["conflicts"]))
        files = st["files"]
        if not files:
            return {"token": None, "files": [], "message": "", "stat": "", "groups": st["groups"]}
        token = secrets.token_urlsafe(12)
        previews.clear()
        previews[token] = files
        stat = gitops.run_git(root, "diff", "--stat", "HEAD").stdout if files else ""
        untracked = [f["path"] for f in files if f["xy"] == "??"]
        return {
            "token": token,
            "files": files,
            "groups": st["groups"],
            "message": suggest_message(files),
            "stat": stat.strip(),
            "untracked": untracked,
        }

    def added_log_lines() -> list[str]:
        r = gitops.run_git(root, "diff", "HEAD", "--", "log.md")
        lines = [ln[1:] for ln in r.stdout.splitlines() if ln.startswith("+") and not ln.startswith("+++")]
        if not r.stdout.strip():
            st = gitops.run_git(root, "status", "--porcelain=v1", "--", "log.md").stdout
            if st.startswith("??"):
                lines = (root / "log.md").read_text(encoding="utf-8").splitlines()
        return [ln for ln in lines if LINE_RE.match(ln)]

    def suggest_message(files: list[dict[str, Any]]) -> str:
        """Follow the schema's `<round id | catchup <initials> | tend>`."""
        conv = state.conversation()
        rounds: list[str] = []
        for f in files:
            m = re.match(rf"^nodes/({re.escape(me)}-\d+)\.md$", f["path"])
            if m and f["change"] == "new":
                n = conv.nodes.get(m.group(1))
                if n and n.round and n.round not in rounds:
                    rounds.append(n.round)
        if rounds:
            return ", ".join(sorted(rounds))
        paths = {f["path"] for f in files}
        events = []
        for line in added_log_lines():
            m = LINE_RE.match(line)
            parts = [p.strip() for p in m.group(2).split(" | ")] if m else []
            if len(parts) >= 3 and parts[1] == me:
                target = parts[2].split(" ", 1)[0]
                verb = {"resolve AGREED": "agree", "resolve PROPOSED": "propose", "resolve DECLINED": "decline"}.get(parts[0], parts[0])
                if verb != "catchup":
                    events.append(f"{verb} {target}")
        if f"state/{me}.md" in paths and not events:
            return f"catchup {me}"
        if events:
            msg = f"{me}: " + ", ".join(dict.fromkeys(events))
            if f"state/{me}.md" in paths:
                msg = f"catchup {me}; " + msg
            return msg
        return f"{me}: update"

    # ------------------------------------------------------------ jobs

    @app.post("/api/sync/pull")
    def pull():
        def work(job: gitops.Job):
            code = gitops.stream_git(job, root, "pull", "--ff-only")
            if code != 0:
                job.emit("")
                job.emit("→ The pull didn't complete, and the app won't try to fix it.")
                job.emit("→ Usually this means both of you committed since the last sync (the histories have diverged),")
                job.emit("→ or a local change would be overwritten. Resolve it in a terminal or GitHub Desktop, then come back.")
                job.finish(False, step="pull")
                return
            embed(job)
            job.finish(True)

        return start("Pull (fast-forward only)", work)

    @app.post("/api/sync/fetch")
    def fetch():
        def work(job: gitops.Job):
            code = gitops.stream_git(job, root, "fetch")
            job.finish(code == 0)

        return start("Check for new commits", work)

    @app.post("/api/sync/commit")
    def commit(body: CommitBody):
        files = previews.pop(body.token, None)
        if files is None:
            raise HTTPException(410, "This commit preview has expired. Review the changes again.")
        message = body.message.strip()
        if not message:
            raise HTTPException(400, "The commit message is empty.")
        now = status()
        key = lambda fs: sorted((f["xy"], f["path"], f["orig"] or "") for f in fs)  # noqa: E731
        if key(now.get("files", [])) != key(files):
            raise HTTPException(409, "Files changed since you reviewed them. Review the changes again.")

        def work(job: gitops.Job):
            paths: list[str] = []
            for f in files:
                paths.append(f["path"])
                if f["orig"]:
                    paths.append(f["orig"])
            fd, tmp = tempfile.mkstemp(prefix="convotree-paths-", suffix=".txt")
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(b"\0".join(p.encode("utf-8") for p in paths) + b"\0")
                code = gitops.stream_git(job, root, "add", "-A", f"--pathspec-from-file={tmp}", "--pathspec-file-nul")
            finally:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
            if code != 0:
                job.finish(False, step="add")
                return
            code = gitops.stream_git(job, root, "commit", "-m", message)
            if code != 0:
                job.finish(False, step="commit")
                return
            push_and_embed(job)

        return start("Commit and push", work)

    def push_and_embed(job: gitops.Job) -> None:
        before = len(job.lines)
        code = gitops.stream_git(job, root, "push")
        if code != 0:
            output = "\n".join(job.lines[before:])
            job.emit("")
            if PUSH_REJECTED.search(output):
                job.emit("→ The push was rejected: your friend pushed commits you don't have yet.")
                job.emit("→ Your commit is saved locally. Pull first, then push again.")
                job.result["push_rejected"] = True
            else:
                job.emit("→ The push failed. Your commit is saved locally; push again once the problem above is fixed.")
            embed(job)  # the commit still changed the files locally
            job.finish(False, step="push")
            return
        embed(job)
        job.finish(True)

    @app.post("/api/sync/push")
    def push():
        return start("Push", push_and_embed)

    @app.post("/api/sync/qmd-embed")
    def qmd_embed():
        def work(job: gitops.Job):
            embed(job)
            job.finish(not job.result.get("qmd_missing") and not job.result.get("qmd_failed"))

        return start("qmd embed", work)

    @app.get("/api/sync/jobs/{job_id}")
    def job_state(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "no such job")
        return {"title": job.title, "lines": job.lines, "done": job.done, "ok": job.ok, "result": job.result}

    @app.get("/api/sync/jobs/{job_id}/stream")
    def job_stream(job_id: str):
        job = jobs.get(job_id)
        if job is None:
            raise HTTPException(404, "no such job")

        def events() -> Iterator[str]:
            for i, line in job.follow():
                if line is None:
                    yield ": keep-alive\n\n"
                else:
                    yield f"data: {json.dumps({'i': i, 'line': line})}\n\n"
            yield f"event: done\ndata: {json.dumps({'ok': job.ok, 'result': job.result})}\n\n"

        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
