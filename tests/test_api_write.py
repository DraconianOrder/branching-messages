import pytest
from conftest import TODAY
from fastapi.testclient import TestClient

from convotree.config import Config
from convotree.server.app import create_app

H = {"X-Convotree": "1"}


@pytest.fixture
def client(repo_copy):
    cfg = Config(repo_path=repo_copy, me="aa", them="bb")
    c = TestClient(create_app(cfg, today=TODAY), base_url="http://127.0.0.1:8765")
    c.repo = repo_copy
    return c


def post(c, path, json=None):
    return c.post(path, json=json, headers=H)


def test_preview_writes_nothing_then_apply(client):
    before = (client.repo / "nodes" / "aa-0007.md").read_bytes()
    plan = post(client, "/api/actions/park/preview", {"id": "aa-0007"}).json()
    assert [c["path"] for c in plan["changes"]] == ["nodes/aa-0007.md", "log.md"]
    assert "+status: parked" in plan["changes"][0]["diff"]
    assert (client.repo / "nodes" / "aa-0007.md").read_bytes() == before
    r = post(client, f"/api/plans/{plan['token']}/apply")
    assert r.status_code == 200
    assert client.get("/api/nodes/aa-0007").json()["status"] == "parked"
    # a token is single-use
    assert post(client, f"/api/plans/{plan['token']}/apply").status_code == 410


def test_conflict_is_409(client):
    plan = post(client, "/api/actions/park/preview", {"id": "aa-0007"}).json()
    p = client.repo / "nodes" / "aa-0007.md"
    p.write_bytes(p.read_bytes() + b"\nchanged by Claude\n")
    r = post(client, f"/api/plans/{plan['token']}/apply")
    assert r.status_code == 409 and "Nothing was written" in r.json()["detail"]


def test_bad_action_is_400(client):
    r = post(client, "/api/actions/agree/preview", {"id": "bb-0012"})
    assert r.status_code == 400 and "not a conclusion" in r.json()["detail"]


def test_agree_and_mark_seen(client):
    plan = post(client, "/api/actions/agree/preview", {"id": "bb-0014"}).json()
    post(client, f"/api/plans/{plan['token']}/apply")
    assert client.get("/api/nodes/aa-0002").json()["status"] == "resolved"
    plan = post(client, "/api/actions/mark-seen/preview").json()
    post(client, f"/api/plans/{plan['token']}/apply")
    assert client.get("/api/home").json()["new_since_seen"]["count"] == 0


def test_new_node(client):
    ctx = client.get("/api/write/context").json()
    assert ctx["next_id"] == "aa-0017" and ctx["round"] == "2026-12-12-aa"
    plan = post(client, "/api/actions/new-node/preview", {"title": "Low entropy past", "kind": "answer", "body": "The past hypothesis.", "parents": ["bb-0012"]}).json()
    assert plan["result"]["node_id"] == "aa-0017"
    post(client, f"/api/plans/{plan['token']}/apply")
    n = client.get("/api/nodes/aa-0017").json()
    assert n["problems"] == [] and n["parents"] == ["bb-0012"]


def test_drafts_roundtrip(client):
    r = post(client, "/api/drafts", {"text": "Replying to: [[bb-0012|Why?]]\n\nHello $x$", "title": "Re time"})
    assert r.status_code == 200
    name = r.json()["result"]["name"]
    listed = client.get("/api/drafts").json()["drafts"]
    assert listed[0]["name"] == name and listed[0]["status"] == "pending"
    assert client.get(f"/api/drafts/{name}").json()["text"] == "Replying to: [[bb-0012|Why?]]\n\nHello $x$"
    assert client.put(f"/api/drafts/{name}", json={"text": "Edited"}, headers=H).status_code == 200
    assert client.get(f"/api/drafts/{name}").json()["text"] == "Edited"
    plan = post(client, f"/api/drafts/{name}/delete/preview").json()
    assert plan["changes"][0]["op"] == "delete"
    post(client, f"/api/plans/{plan['token']}/apply")
    assert client.get("/api/drafts").json()["drafts"] == []


def test_draft_name_traversal_refused(client):
    assert client.get("/api/drafts/..%5Clog.md").status_code in (400, 404)
    assert post(client, "/api/drafts/..%2F..%2Flog.md/delete/preview").status_code in (400, 404)
