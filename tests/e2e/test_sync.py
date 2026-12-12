"""The Sync panel against a temporary repo and a local bare remote."""

import pytest
from gitutil import friend_clone, git
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


@pytest.fixture(autouse=True)
def no_qmd(monkeypatch):
    monkeypatch.setattr("convotree.gitops.qmd_exe", lambda: None)


def park(page, server, node_id):
    page.goto(server.url + f"/#/node/{node_id}")
    page.get_by_role("button", name="Park", exact=True).click()
    page.locator("dialog[open]").get_by_role("button", name="Park it").click()
    expect(page.locator("dialog[open]")).to_have_count(0)


def test_commit_and_push(page, server, git_repo, shots):
    _work, remote = git_repo
    park(page, server, "bb-0016")
    page.goto(server.url + "/#/sync")
    expect(page.locator(".group")).to_have_count(2)  # theirs: bb-0016, shared: log.md
    page.screenshot(path=str(shots / "sync-changes-light.png"), full_page=True)
    page.get_by_role("button", name="Commit and push…").click()
    expect(page.locator(".commit input")).to_have_value("aa: park bb-0016")
    page.screenshot(path=str(shots / "sync-review-light.png"), full_page=True)
    page.locator(".commit").get_by_role("button", name="Commit and push").click()
    expect(page.locator(".job .ok")).to_have_text("done", timeout=20000)
    expect(page.locator(".console")).to_contain_text("$ git push")
    expect(page.locator(".console")).to_contain_text("qmd isn't installed")
    expect(page.get_by_text("No local changes.")).to_be_visible()
    assert git(remote, "log", "-1", "--format=%s", "main").strip() == "aa: park bb-0016"


def test_pull_shows_new_nodes(page, server, git_repo, tmp_path):
    work, remote = git_repo
    friend = friend_clone(tmp_path, remote)
    text = (friend / "nodes" / "bb-0016.md").read_text(encoding="utf-8")
    (friend / "nodes" / "bb-0019.md").write_text(text.replace("bb-0016", "bb-0019").replace("Damping always comes with noise", "Friction is a fluctuation too").replace("round: 2026-11-29-bb", "round: 2026-12-10-bb").replace("created: 2026-11-29", "created: 2026-12-10"), encoding="utf-8")
    git(friend, "add", "-A")
    git(friend, "commit", "-m", "2026-12-10-bb")
    git(friend, "push")
    page.goto(server.url + "/#/sync")
    page.get_by_role("button", name="Pull", exact=True).click()
    expect(page.locator(".job .ok")).to_have_text("done", timeout=20000)
    page.goto(server.url + "/#/")
    expect(page.locator("#new")).to_contain_text("Friction is a fluctuation too")


def test_push_rejected_then_diverged_pull(page, server, git_repo, tmp_path, shots):
    work, remote = git_repo
    friend = friend_clone(tmp_path, remote)
    (friend / "outputs" / "tend-2026-12-11.md").write_text("# Tend\n", encoding="utf-8")
    git(friend, "add", "-A")
    git(friend, "commit", "-m", "tend")
    git(friend, "push")
    park(page, server, "bb-0016")
    page.goto(server.url + "/#/sync")
    page.get_by_role("button", name="Commit and push…").click()
    page.locator(".commit").get_by_role("button", name="Commit and push").click()
    expect(page.locator(".job .failed")).to_have_text("stopped", timeout=20000)
    expect(page.locator(".job .notice")).to_contain_text("Your friend pushed first")
    page.locator(".job .notice").get_by_role("button", name="Pull now").click()
    expect(page.locator(".job .failed")).to_have_text("stopped", timeout=20000)
    expect(page.locator(".console")).to_contain_text("won't try to fix it")
    page.screenshot(path=str(shots / "sync-diverged-light.png"), full_page=True)
    # the app never rewrote anything: our commit is still there, theirs isn't merged
    assert git(work, "log", "-1", "--format=%s").strip() == "aa: park bb-0016"
    assert not (work / "outputs" / "tend-2026-12-11.md").exists()
