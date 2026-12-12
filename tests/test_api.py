import pytest
from conftest import FIXTURE, TODAY
from fastapi.testclient import TestClient

from convotree.config import Config
from convotree.server.app import create_app


def make_client(repo=FIXTURE) -> TestClient:
    cfg = Config(repo_path=repo, me="aa", them="bb")
    return TestClient(create_app(cfg, today=TODAY), base_url="http://127.0.0.1:8765")


@pytest.fixture
def client():
    return make_client()


def test_meta(client):
    m = client.get("/api/meta").json()
    assert m["me"] == "aa" and m["repo_exists"] and m["counts"]["nodes"] == 34
    assert m["today"] == "2026-12-12"


def test_home(client):
    h = client.get("/api/home").json()
    assert [n["id"] for n in h["awaiting_me"]] == ["bb-0012"]
    assert h["awaiting_me"][0]["age_weeks"] == 7
    assert [n["id"] for n in h["conclusions_awaiting_me"]] == ["bb-0014"]
    assert h["new_since_seen"]["count"] == 5
    assert {g["root"]["id"] for g in h["new_since_seen"]["groups"]} == {"aa-0002", "bb-0010", "bb-0016", "bb-0017", "aa-0001"}
    assert h["frontier"]["size"] == 7 and len(h["frontier"]["history"]) == 5
    assert [d["id"] for d in h["dormant"]] == ["aa-0006"]
    assert {p["node_id"] for p in h["problems"]} == {"bb-0017", "bb-0018"}


def test_tree(client):
    t = client.get("/api/tree").json()
    assert len(t["nodes"]) == 34
    assert set(t["top_roots"]) == {"aa-0001", "aa-0002", "aa-0006", "bb-0002", "bb-0010", "bb-0016", "bb-0017"}
    types = {e["type"] for e in t["edges"]}
    assert types == {"parent", "duplicates", "see_also", "contradicts", "answers", "generalises", "resolves"}


def test_node(client):
    n = client.get("/api/nodes/bb-0013").json()
    assert [p["id"] for p in n["parent_nodes"]] == ["aa-0011", "aa-0012"]
    assert n["actions"] == {"park": True}
    c = client.get("/api/nodes/bb-0014").json()
    assert c["actions"] == {"park": True, "agree": True} and [r["id"] for r in c["conclusion_roots"]] == ["aa-0002"]
    assert client.get("/api/nodes/aa-0008").json()["actions"] == {"unpark": True}


def test_broken_parent_suggests_the_likely_target(client):
    n = client.get("/api/nodes/bb-0017").json()
    assert n["missing_parents"][0]["suggest"]["id"] == "aa-0015"
    assert "a typo?" in n["problems"][0]["message"]


def test_node_404(client):
    assert client.get("/api/nodes/zz-0001").status_code == 404


def test_branch(client):
    b = client.get("/api/branch/aa-0011").json()
    assert b["branch_root"]["id"] == "aa-0001"
    assert [a["id"] for a in b["ancestors"]][0] == "aa-0001"
    assert b["digest"]["stale"] is True
    dates = [t["created"] for t in b["transcript"]]
    assert dates == sorted(dates)


def test_foreign_host_is_refused():
    c = TestClient(create_app(Config(repo_path=FIXTURE, me="aa", them="bb"), today=TODAY), base_url="http://evil.example")
    assert c.get("/api/meta").status_code == 403


def test_writes_need_the_header_and_a_local_origin(client):
    assert client.post("/api/actions/park/preview", json={"id": "aa-0007"}).status_code == 403
    r = client.post("/api/actions/park/preview", json={"id": "aa-0007"}, headers={"X-Convotree": "1", "Origin": "http://evil.example"})
    assert r.status_code == 403


def test_missing_repo_does_not_crash(tmp_path):
    c = make_client(tmp_path / "nope")
    assert c.get("/api/home").status_code == 200
    assert c.get("/api/meta").json()["repo_exists"] is False


def test_index_served(client):
    r = client.get("/")
    assert r.status_code in (200, 503)
