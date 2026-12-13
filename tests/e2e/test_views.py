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


def test_branch_view_and_transcript(page, server, console_errors):
    page.goto(server.url + "/#/branch/aa-0007")
    expect(page.locator(".path li")).to_have_count(5)
    expect(page.locator(".digest .stale")).to_contain_text("Out of date")
    page.get_by_role("tab", name="Transcript").click()
    expect(page.locator(".letter").first).to_contain_text("Entropy measures missing information")
    expect(page.locator(".letter.context")).to_have_count(4)
    page.goto(server.url + "/#/branch/aa-0002")
    expect(page.locator(".digest .fresh")).to_contain_text("Current as of")
    assert console_errors == []


def test_graph_click_opens_node(page, server, console_errors):
    page.goto(server.url + "/#/graph")
    page.wait_for_function("() => window.__cy && window.__cy.nodes().length === 34")
    assert page.evaluate("window.__cy.edges('.typed').length") == 7
    box = page.locator(".canvas").bounding_box()
    pos = page.evaluate("(() => { const p = window.__cy.$id('bb-0013').renderedPosition(); return [p.x, p.y]; })()")
    page.mouse.click(box["x"] + pos[0], box["y"] + pos[1])
    expect(page).to_have_url(re.compile(r"#/node/bb-0013$"))
    assert console_errors == []


VIEW = "(() => { const c = window.__cy; return [c.zoom(), c.pan().x, c.pan().y]; })()"


def test_graph_keeps_zoom(page, server):
    page.goto(server.url + "/#/graph")
    page.wait_for_function("() => window.__cy && window.__cy.nodes().length === 34")
    # the graph is redrawn once the initials arrive, to colour it by author
    expect(page.locator(".legend .who")).to_have_count(2)
    page.evaluate("window.__cy.zoom({ level: 1.7, renderedPosition: { x: 200, y: 150 } }); window.__cyBefore = window.__cy")
    view = page.evaluate(VIEW)
    assert view[0] == pytest.approx(1.7)

    # the background check for changes (every 10 s, and on focus) leaves the graph alone
    with page.expect_response(re.compile(r"/api/meta$")):
        page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__cy === window.__cyBefore")
    assert page.evaluate(VIEW) == pytest.approx(view)

    # hiding and showing typed links keeps the view
    page.get_by_label("Typed links").uncheck()
    assert page.evaluate("window.__cy.edges('.typed').filter(e => e.style('display') !== 'none').length") == 0
    page.get_by_label("Typed links").check()
    assert page.evaluate("window.__cy.edges('.typed').filter(e => e.style('display') !== 'none').length") == 7
    assert page.evaluate(VIEW) == pytest.approx(view)

    # a real change on disk redraws the graph, still at the same zoom and pan
    p = server.repo / "nodes" / "bb-0016.md"
    p.write_text(p.read_text(encoding="utf-8").replace("title: Damping always comes with noise", "title: Damping always comes with jiggle"), encoding="utf-8")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    page.wait_for_function("() => window.__cy !== window.__cyBefore && window.__cy.$id('bb-0016').data('label').includes('jiggle')", timeout=5000)
    assert page.evaluate(VIEW) == pytest.approx(view)

    # a different scope starts fitted to the screen
    page.goto(server.url + "/#/graph/aa-0008")
    page.wait_for_function("() => window.__cy && window.__cy.nodes().length < 34")
    assert page.evaluate("window.__cy.zoom()") != pytest.approx(1.7)


def test_graph_branch_scope(page, server):
    page.goto(server.url + "/#/graph/aa-0008")
    page.wait_for_function("() => window.__cy && window.__cy.nodes().length > 0")
    ids = set(page.evaluate("window.__cy.nodes().map(n => n.id())"))
    assert {"aa-0008", "bb-0009", "aa-0014", "bb-0004", "aa-0001"} <= ids and "bb-0010" not in ids
