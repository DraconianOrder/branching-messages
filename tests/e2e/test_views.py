"""Read-only views in a real browser."""

import re

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e


@pytest.fixture
def console_errors(page):
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    return errors


def test_home(page, server, console_errors):
    page.goto(server.url + "/#/")
    expect(page.locator(".lede")).to_contain_text("added 5 nodes in 2 rounds")
    expect(page.locator("#owe .nodeline")).to_have_count(2)
    expect(page.locator("#dormant .nodeline")).to_have_count(1)
    expect(page.locator("#problems li")).to_have_count(2)
    assert console_errors == []


def test_outline_keyboard(page, server, console_errors):
    page.goto(server.url + "/#/outline")
    rows = page.locator(".tree [role=treeitem]")
    expect(rows.first).to_be_visible()
    page.keyboard.press("j")
    page.keyboard.press("j")
    selected = page.locator(".tree [aria-selected=true]")
    expect(selected).to_have_attribute("data-index", "2")
    # fold the selected subtree with h, unfold with l
    before = rows.count()
    page.keyboard.press("k")  # row 1: Op-amp root, which has children
    page.keyboard.press("h")
    expect(rows).not_to_have_count(before)
    page.keyboard.press("l")
    expect(rows).to_have_count(before)
    page.keyboard.press("Enter")
    expect(page).to_have_url(re.compile(r"#/node/[a-z]{2}-\d{4}$"))
    assert console_errors == []


def test_outline_focus_param(page, server):
    page.goto(server.url + "/#/outline?focus=aa-0014")  # inside the folded parked subtree
    expect(page.locator(".tree [aria-selected=true]")).to_contain_text("Does erasure cost apply")


def test_node_view_renders_maths_and_links(page, server, console_errors):
    page.goto(server.url + "/#/node/aa-0012")
    expect(page.locator("h1")).to_have_text("Resistors make thermal noise")
    expect(page.locator(".prose .katex-display")).to_have_count(1)
    expect(page.locator(".lt.see_also")).to_be_visible()
    page.locator(".linkgroup .nodeline").first.click()
    expect(page).to_have_url(re.compile(r"#/node/bb-0004$"))
    assert console_errors == []


def test_unknown_node(page, server):
    page.goto(server.url + "/#/node/zz-0001")
    expect(page.locator(".notice")).to_contain_text("There's no node")


def test_picks_up_changes_on_disk(page, server):
    page.goto(server.url + "/#/node/bb-0016")
    expect(page.locator("h1")).to_have_text("Damping always comes with noise")
    p = server.repo / "nodes" / "bb-0016.md"
    p.write_text(p.read_text(encoding="utf-8").replace("title: Damping always comes with noise", "title: Damping always comes with jiggle"), encoding="utf-8")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.locator("h1")).to_have_text("Damping always comes with jiggle", timeout=5000)
