"""Write actions in a real browser, against a temporary git copy."""

import re
import subprocess

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


def log_tail(repo, n=1):
    return (repo / "log.md").read_text(encoding="utf-8").splitlines()[-n:]


def test_park_shows_plan_then_writes(page, server, shots):
    page.goto(server.url + "/#/node/aa-0007")
    page.get_by_role("button", name="Park", exact=True).click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("Park aa-0007")
    expect(dlg.locator(".files > li")).to_have_count(2)
    expect(dlg).to_contain_text("status: (blank) → parked")
    dlg.get_by_text("Show the diff").first.click()
    page.screenshot(path=str(shots / "dialog-park-light.png"))
    assert "parked" not in (server.repo / "nodes" / "aa-0007.md").read_text(encoding="utf-8")
    dlg.get_by_role("button", name="Park it").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    expect(page.locator(".kicker .status")).to_have_text("parked")
    assert log_tail(server.repo) == ["## [2026-12-12] park | aa | aa-0007 Observer-dependence is fine for thermodynamics"]
    page.get_by_role("button", name="Unpark").click()
    page.locator("dialog[open]").get_by_role("button", name="Unpark it").click()
    expect(page.locator(".kicker .status")).to_have_count(0)


def test_conflict_offers_to_prepare_again(page, server):
    page.goto(server.url + "/#/node/aa-0009")
    page.get_by_role("button", name="Park", exact=True).click()
    dlg = page.locator("dialog[open]")
    expect(dlg.locator(".files > li")).to_have_count(2)
    p = server.repo / "log.md"
    p.write_text(p.read_text(encoding="utf-8") + "## [2026-12-12] tend | report: x | fixes applied: 0\n", encoding="utf-8")
    dlg.get_by_role("button", name="Park it").click()
    expect(dlg.locator(".notice.error")).to_contain_text("changed on disk")
    dlg.get_by_role("button", name="Prepare again").click()
    dlg.get_by_role("button", name="Park it").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    assert log_tail(server.repo, 2)[0].endswith("tend | report: x | fixes applied: 0")


def test_agree_resolves_branch(page, server):
    page.goto(server.url + "/#/node/bb-0014")
    page.get_by_role("button", name="Agree to this conclusion").click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("agreed_by: [bb] → [bb, aa]")
    expect(dlg).to_contain_text("status: resolving → resolved")
    dlg.get_by_role("button", name="Agree and write").click()
    expect(page.locator("article header .meta-line")).to_contain_text("agreed by bb, aa")
    page.goto(server.url + "/#/")
    expect(page.locator("#owe .nodeline")).to_have_count(1)


def test_mark_all_seen(page, server):
    page.goto(server.url + "/#/")
    page.get_by_role("button", name="Mark all as seen").click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("state/aa.md")
    expect(dlg).to_contain_text("rounds seen: 2026-11-29-bb, 2026-11-29-bb-b | new nodes: 5")
    dlg.get_by_role("button", name="Mark as seen").click()
    expect(page.locator(".lede")).to_contain_text("Nothing new from")


def test_draft_box(page, server, shots):
    page.goto(server.url + "/#/draft?reply=bb-0012")
    editor = page.locator("#draft-text")
    expect(editor).to_have_value(re.compile(r"^Replying to: \[\[bb-0012\|Why does coarse-graining pick a time direction\?\]\]"))
    editor.press("End")
    editor.type("The past hypothesis does it: $S_0 \\ll S_{max}$.")
    page.locator("input[placeholder^='e.g. Re time']").fill("Re: time's arrow")
    expect(page.locator(".preview .katex")).to_have_count(1)
    page.screenshot(path=str(shots / "draft-light.png"), full_page=True)
    page.get_by_role("button", name="Save to inbox").click()
    expect(page.locator(".savestate")).to_contain_text("Saved to inbox/aa/2026-12-12")
    files = list((server.repo / "inbox" / "aa").glob("*.md"))
    assert len(files) == 1 and files[0].name.endswith("Re time's arrow.md")
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith("---\nauthor: aa\ncreated: 2026-12-12 ") and "status: pending" in text and "$S_0 \\ll S_{max}$" in text
    # drafts never reach git
    status = subprocess.run(["git", "status", "--porcelain"], cwd=server.repo, capture_output=True, text=True).stdout
    assert "inbox" not in status
    # edit, then delete with a confirm
    editor.fill("Changed my mind.")
    page.keyboard.press("Control+s")
    expect(page.locator(".savestate")).to_contain_text("Saved inbox/aa/")
    assert files[0].read_text(encoding="utf-8").endswith("Changed my mind.")
    page.locator(".drafts").get_by_role("button", name="Delete").click()
    page.locator("dialog[open]").get_by_role("button", name="Delete the draft").click()
    expect(page.locator(".drafts li")).to_have_count(0)
    assert not files[0].exists()


def test_write_node_by_hand(page, server, shots):
    page.goto(server.url + "/#/write?parent=bb-0012")
    page.locator(".kind-opt:has(input[value=answer])").click()
    expect(page.locator(".chips")).to_contain_text("Why does coarse-graining pick a time direction?")
    page.locator("input[placeholder^='e.g. Feedback']").fill("The past hypothesis breaks the symmetry")
    page.locator("#node-body").fill("The universe started in a low-entropy state:\n\n$$S(t_0) \\ll S_{max}$$")
    page.get_by_text("Typed links").click()
    page.locator("#link-see_also").fill("thermostat")
    page.locator("#link-see_also-list [role=option]").first.click()
    page.screenshot(path=str(shots / "write-light.png"), full_page=True)
    page.get_by_role("button", name="Review the file…").click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("nodes/aa-0017.md")
    expect(dlg).to_contain_text("+ ## [2026-12-12] manual | aa | aa-0017")
    dlg.get_by_role("button", name="Write the node").click()
    expect(page).to_have_url(re.compile(r"#/node/aa-0017$"))
    expect(page.locator("h1")).to_have_text("The past hypothesis breaks the symmetry")
    expect(page.locator(".prose .katex-display")).to_have_count(1)
    expect(page.locator(".notice")).to_have_count(0)  # validates cleanly
    text = (server.repo / "nodes" / "aa-0017.md").read_text(encoding="utf-8")
    assert "kind: answer" in text and "round: 2026-12-12-aa" in text and "see_also:" in text


def test_write_reply_to_conclusion_declines(page, server):
    page.goto(server.url + "/#/write?parent=bb-0014")
    expect(page.locator(".check")).to_contain_text("declines")
    page.locator("input[placeholder^='e.g. Feedback']").fill("Not yet: witnesses matter")
    page.locator("#node-body").fill("I'm not ready to close this one.")
    page.get_by_role("button", name="Review the file…").click()
    dlg = page.locator("dialog[open]")
    expect(dlg).to_contain_text("nodes/aa-0002.md")
    expect(dlg).to_contain_text("resolve DECLINED")
    dlg.get_by_role("button", name="Write the node").click()
    expect(page).to_have_url(re.compile(r"#/node/aa-0017$"))
    assert "status: open" in (server.repo / "nodes" / "aa-0002.md").read_text(encoding="utf-8")
