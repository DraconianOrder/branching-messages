"""Round-trip frontmatter edits: only the intended lines may change.

This is the test CLAUDE.md asks to keep passing.
"""

import difflib
from pathlib import Path

import pytest
from conftest import FIXTURE

from convotree.core.fmedit import FrontmatterEditError, FrontmatterEditor, edit_frontmatter
from convotree.core.model import STATE_KEY_ORDER
from convotree.core.parse import load_yaml, split_frontmatter

NODE_FILES = sorted((FIXTURE / "nodes").glob("*.md"))
OWNED = ("status:", "parked_by:", "parked_on:", "agreed_by:", "  - aa", "  - bb")


def variants(text: str):
    yield "lf", text
    yield "crlf", text.replace("\n", "\r\n")
    yield "bom", "﻿" + text


def changed_lines(a: str, b: str) -> list[str]:
    out = []
    for line in difflib.ndiff(a.splitlines(keepends=True), b.splitlines(keepends=True)):
        if line[:2] in ("- ", "+ "):
            out.append(line[2:])
    return out


def meta(text: str) -> dict:
    return load_yaml(split_frontmatter(text).fm_text) or {}


@pytest.mark.parametrize("path", NODE_FILES, ids=lambda p: p.stem)
@pytest.mark.parametrize("variant", ["lf", "crlf", "bom"])
def test_park_edit_round_trips(path: Path, variant: str):
    text = dict(variants(path.read_bytes().decode("utf-8")))[variant]
    if split_frontmatter(text) is None:
        pytest.skip("no frontmatter")
    new = edit_frontmatter(text, {"status": "parked", "parked_by": "aa", "parked_on": "2026-12-12"})

    # body and fences byte-identical
    a, b = split_frontmatter(text), split_frontmatter(new)
    assert a.head == b.head and a.close == b.close and a.body == b.body
    # only owned lines changed
    for line in changed_lines(text, new):
        assert line.startswith(OWNED), f"unexpected change: {line!r}"
    # every line keeps the file's line ending
    if variant == "crlf":
        assert "\n" not in new.replace("\r\n", "")
    # fields: only the three changed, nothing reordered
    ma, mb = meta(text), meta(new)
    for k in ma:
        if k not in ("status", "parked_by", "parked_on"):
            assert ma[k] == mb[k]
    assert [k for k in mb if k in ma] == list(ma)
    assert mb["status"] == "parked" and mb["parked_by"] == "aa" and str(mb["parked_on"]) == "2026-12-12"


WITH_OWNED = [p for p in NODE_FILES if any(k in meta(p.read_text(encoding="utf-8")) for k in ("status", "parked_by", "parked_on"))]


@pytest.mark.parametrize("path", WITH_OWNED, ids=lambda p: p.stem)
def test_setting_current_values_is_byte_identical(path: Path):
    text = path.read_bytes().decode("utf-8")
    m = meta(text)
    edits = {k: (str(m[k]) if m.get(k) is not None else None) for k in ("status", "parked_by", "parked_on") if k in m}
    assert edit_frontmatter(text, edits) == text


def test_comments_are_kept_at_their_column():
    text = (FIXTURE / "nodes" / "aa-0001.md").read_text(encoding="utf-8")
    new = edit_frontmatter(text, {"status": "parked", "parked_by": "bb", "parked_on": "2026-12-12"})
    assert "status: parked          # only on branch roots — see Status\n" in new
    assert "parked_by: bb           # with status: parked\n" in new
    assert "parked_on: 2026-12-12\n" in new
    assert "# Typed links: lists of" in new
    assert new.index("status:") == text.index("status:")


def test_missing_key_inserted_in_schema_order():
    text = (FIXTURE / "nodes" / "aa-0007.md").read_text(encoding="utf-8")
    new = edit_frontmatter(text, {"status": "parked", "parked_by": "aa", "parked_on": "2026-12-12"})
    keys = list(meta(new))
    assert keys.index("parent") < keys.index("status") < keys.index("created")
    assert keys.index("summary_by") < keys.index("parked_by") < keys.index("parked_on")
    assert changed_lines(text, new) == ["status: parked\n", "parked_by: aa\n", "parked_on: 2026-12-12\n"]


def test_unpark_blanks_values_and_keeps_keys():
    text = (FIXTURE / "nodes" / "aa-0008.md").read_text(encoding="utf-8")
    new = edit_frontmatter(text, {"status": "open", "parked_by": None, "parked_on": None})
    assert "parked_by:\n" in new and "parked_on:\n" in new and "status: open\n" in new


def test_agree_flow_list():
    text = (FIXTURE / "nodes" / "bb-0014.md").read_text(encoding="utf-8")
    new = FrontmatterEditor(text).add_to_list("agreed_by", "aa").apply()
    assert changed_lines(text, new) == ["agreed_by: [bb]\n", "agreed_by: [bb, aa]\n"]


def test_agree_block_list():
    text = (FIXTURE / "nodes" / "bb-0005.md").read_text(encoding="utf-8").replace("  - aa\n", "")
    new = FrontmatterEditor(text).add_to_list("agreed_by", "aa").apply()
    assert "agreed_by:\n  - bb\n  - aa\n" in new


def test_agree_adds_missing_list_and_is_idempotent():
    text = "---\nid: aa-0001\nkind: conclusion\ntags: []\n---\nBody\n"
    new = FrontmatterEditor(text).add_to_list("agreed_by", "bb").apply()
    assert "agreed_by: [bb]\ntags: []\n" in new
    assert FrontmatterEditor(new).add_to_list("agreed_by", "bb").apply() == new


def test_agree_empty_and_quoted_lists():
    assert "agreed_by: [aa]" in edit_frontmatter("---\nagreed_by: []\n---\n", add_to_lists={"agreed_by": "aa"})
    assert "agreed_by: [aa]" in edit_frontmatter("---\nagreed_by:\n---\n", add_to_lists={"agreed_by": "aa"})
    assert 'agreed_by: ["bb", "aa"]' in edit_frontmatter('---\nagreed_by: ["bb"]\n---\n', add_to_lists={"agreed_by": "aa"})


def test_state_file_edit():
    text = (FIXTURE / "state" / "aa.md").read_text(encoding="utf-8")
    new = edit_frontmatter(text, {"last_caught_up": "2026-12-12", "last_round_seen": "2026-11-29-bb-b"}, key_order=STATE_KEY_ORDER)
    assert new == "---\nperson: aa\nlast_caught_up: 2026-12-12\nlast_round_seen: 2026-11-29-bb-b\n---\n"


def test_refuses_invalid_yaml():
    with pytest.raises(FrontmatterEditError):
        edit_frontmatter("---\ntitle: a: b: [\n---\n", {"status": "open"})


def test_refuses_file_without_frontmatter():
    with pytest.raises(FrontmatterEditError):
        edit_frontmatter("hello\n", {"status": "open"})


def test_value_needing_quotes_round_trips():
    new = edit_frontmatter("---\nid: x\n---\n", {"parked_by": "a: b"})
    assert meta(new)["parked_by"] == "a: b"
