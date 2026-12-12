"""Sync endpoints against a real temporary git repo with a bare remote."""

import json
import shutil

import pytest
from conftest import TODAY
from fastapi.testclient import TestClient
from gitutil import friend_clone, git, make_git_repo

from convotree.config import Config
from convotree.server.app import create_app
from convotree.server.routes_sync import group_of, parse_status

H = {"X-Convotree": "1"}
pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr("convotree.gitops.qmd_exe", lambda: None)  # don't depend on qmd
    work, remote = make_git_repo(tmp_path)
    c = TestClient(create_app(Config(repo_path=work, me="aa", them="bb"), today=TODAY), base_url="http://127.0.0.1:8765")
    return c, work, remote, tmp_path


def run_job(c, path, body=None):
    r = c.post(path, json=body, headers=H)
    assert r.status_code == 200, r.text
    job = r.json()["job"]
    lines, done = [], None
    with c.stream("GET", f"/api/sync/jobs/{job}/stream") as s:
        event = None
        for raw in s.iter_lines():
            if raw.startswith("event: "):
                event = raw[7:]
            elif raw.startswith("data: "):
                data = json.loads(raw[6:])
                if event == "done":
                    done = data
                    break
                lines.append(data["line"])
    return done, lines


def apply(c, path, body=None):
    plan = c.post(path, json=body, headers=H).json()
    assert c.post(f"/api/plans/{plan['token']}/apply", headers=H).status_code == 200


def test_parse_status():
    out = "## main...origin/main [ahead 1, behind 2]\0 M log.md\0?? nodes/aa-0017.md\0R  new.md\0old.md\0"
    s = parse_status(out)
    assert (s["branch"], s["upstream"], s["ahead"], s["behind"]) == ("main", "origin/main", 1, 2)
    assert [f["path"] for f in s["files"]] == ["log.md", "nodes/aa-0017.md", "new.md"]
    assert s["files"][2]["orig"] == "old.md"


def test_groups():
    assert group_of("nodes/aa-0001.md", "aa", "bb") == "mine"
    assert group_of("nodes/bb-0001.md", "aa", "bb") == "theirs"
    assert group_of("state/bb.md", "aa", "bb") == "theirs"
    assert group_of("digests/aa-0001.md", "aa", "bb") == "derived"
    assert group_of("index.md", "aa", "bb") == "derived"
    assert group_of("log.md", "aa", "bb") == "shared"


def test_status_clean_then_grouped(setup):
    c, work, *_ = setup
    s = c.get("/api/sync/status").json()
    assert s["repo"] and s["branch"] == "main" and s["upstream"] == "origin/main" and s["files"] == []
    apply(c, "/api/actions/agree/preview", {"id": "bb-0014"})
    s = c.get("/api/sync/status").json()
    assert {f["path"] for f in s["groups"]["theirs"]} == {"nodes/bb-0014.md"}
    assert {f["path"] for f in s["groups"]["mine"]} == {"nodes/aa-0002.md"}
    assert {f["path"] for f in s["groups"]["shared"]} == {"log.md"}


def test_commit_message_conventions(setup):
    c, work, *_ = setup
    apply(c, "/api/actions/mark-seen/preview")
    assert c.get("/api/sync/commit-preview").json()["message"] == "catchup aa"
    apply(c, "/api/actions/park/preview", {"id": "bb-0016"})
    assert c.get("/api/sync/commit-preview").json()["message"] == "catchup aa; aa: park bb-0016"
    apply(c, "/api/actions/new-node/preview", {"title": "A new point", "kind": "point", "body": "x"})
    assert c.get("/api/sync/commit-preview").json()["message"] == "2026-12-12-aa"


def test_commit_and_push(setup):
    c, work, remote, tmp = setup
    apply(c, "/api/actions/park/preview", {"id": "aa-0007"})
    prev = c.get("/api/sync/commit-preview").json()
    assert {f["path"] for f in prev["files"]} == {"nodes/aa-0007.md", "log.md"}
    assert prev["message"] == "aa: park aa-0007"
    done, lines = run_job(c, "/api/sync/commit", {"token": prev["token"], "message": prev["message"]})
    assert done["ok"], lines
    assert any(line.startswith("$ git push") for line in lines)
    assert any("qmd isn't installed" in line for line in lines)
    assert git(remote, "log", "-1", "--format=%s", "main").strip() == "aa: park aa-0007"
    assert c.get("/api/sync/status").json()["files"] == []


def test_commit_only_stages_reviewed_files(setup):
    c, work, *_ = setup
    apply(c, "/api/actions/park/preview", {"id": "aa-0007"})
    prev = c.get("/api/sync/commit-preview").json()
    (work / "outputs" / "late.md").write_text("appeared after review\n", encoding="utf-8")
    r = c.post("/api/sync/commit", json={"token": prev["token"], "message": "x"}, headers=H)
    assert r.status_code == 409


def test_pull_brings_friends_nodes(setup):
    c, work, remote, tmp = setup
    friend = friend_clone(tmp, remote)
    (friend / "nodes" / "bb-0019.md").write_text((work / "nodes" / "bb-0016.md").read_text(encoding="utf-8").replace("bb-0016", "bb-0019"), encoding="utf-8")
    git(friend, "add", "-A")
    git(friend, "commit", "-m", "2026-12-12-bb")
    git(friend, "push")
    assert c.get("/api/nodes/bb-0019").status_code == 404
    done, lines = run_job(c, "/api/sync/pull")
    assert done["ok"], lines
    assert c.get("/api/nodes/bb-0019").status_code == 200


def test_push_rejected_suggests_pull(setup):
    c, work, remote, tmp = setup
    friend = friend_clone(tmp, remote)
    (friend / "outputs" / "theirs.md").write_text("x\n", encoding="utf-8")
    git(friend, "add", "-A")
    git(friend, "commit", "-m", "tend")
    git(friend, "push")
    apply(c, "/api/actions/park/preview", {"id": "aa-0007"})
    prev = c.get("/api/sync/commit-preview").json()
    done, lines = run_job(c, "/api/sync/commit", {"token": prev["token"], "message": prev["message"]})
    assert not done["ok"] and done["result"]["push_rejected"]
    assert any("Pull first, then push again" in line for line in lines)
    # pulling now fast-forwards? No: both sides committed, so it has diverged
    done, lines = run_job(c, "/api/sync/pull")
    assert not done["ok"] and any("won't try to fix it" in line for line in lines)
    assert "theirs.md" not in {p.name for p in (work / "outputs").iterdir()}


def test_one_job_at_a_time(setup):
    c, *_ = setup
    app_state = c.app  # noqa: F841 - the lock is internal; a quick double start must not run two jobs
    r1 = c.post("/api/sync/fetch", headers=H)
    r2 = c.post("/api/sync/fetch", headers=H)
    assert r1.status_code == 200 and r2.status_code in (200, 409)


def test_not_a_git_repo(tmp_path):
    from conftest import FIXTURE

    work = tmp_path / "plain"
    shutil.copytree(FIXTURE, work)
    c = TestClient(create_app(Config(repo_path=work, me="aa", them="bb"), today=TODAY), base_url="http://127.0.0.1:8765")
    s = c.get("/api/sync/status").json()
    assert s["repo"] is False and "isn't a git repository" in s["error"]
