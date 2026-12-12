import datetime as dt

from convotree.core.model import Link
from convotree.core.parse import extract_links, find_wikilinks, load_yaml, parse_digest, parse_node_file, split_frontmatter


def node_text(**fields) -> str:
    base = {
        "id": "aa-0001",
        "title": "A point",
        "author": "aa",
        "kind": "point",
        "status": "open",
        "created": "2026-01-02",
        "round": "2026-01-02-aa",
    }
    base.update(fields)
    lines = ["---"] + [f"{k}: {v}" for k, v in base.items() if v is not None] + ["---", "", "Body."]
    return "\n".join(lines) + "\n"


def messages(pf, severity=None):
    return [p.message for p in pf.problems if severity is None or p.severity == severity]


def test_wikilinks_with_and_without_display():
    assert find_wikilinks("see [[aa-0001|Title here]] and [[bb-0002]]") == [Link("aa-0001", "Title here"), Link("bb-0002", None)]


def test_wikilink_path_and_extension_are_normalised():
    assert find_wikilinks("[[nodes/aa-0001.md|x]]") == [Link("aa-0001", "x")]


def test_extract_quoted_and_list():
    links, notes = extract_links(["[[aa-0001|x]]", "[[bb-0002|y]]"])
    assert [l.target for l in links] == ["aa-0001", "bb-0002"] and notes == []


def test_extract_recovers_unquoted_wikilink():
    # parent: [[aa-0001|Heat, death]]  -> YAML reads a nested list
    value = load_yaml("parent: [[aa-0001|Heat, death]]")["parent"]
    links, notes = extract_links(value)
    assert links == [Link("aa-0001", "Heat, death")]
    assert "unquoted" in notes[0]


def test_extract_recovers_unquoted_block_list():
    value = load_yaml("see_also:\n  - [[aa-0001|x]]\n  - [[bb-0002]]\n")["see_also"]
    links, _ = extract_links(value)
    assert [l.target for l in links] == ["aa-0001", "bb-0002"]


def test_extract_bare_id_is_accepted_with_a_note():
    links, notes = extract_links("aa-0001")
    assert links == [Link("aa-0001", None)] and "bare id" in notes[0]


def test_initials_that_yaml_1_1_reads_as_booleans_stay_strings():
    assert load_yaml("a: no\nb: on\nc: yes\nd: true") == {"a": "no", "b": "on", "c": "yes", "d": True}


def test_split_frontmatter_keeps_every_byte_crlf_and_bom():
    text = "﻿---\r\nid: aa-0001\r\n---\r\n\r\nBody\r\n"
    s = split_frontmatter(text)
    assert s is not None and s.join() == text and s.body == "\r\nBody\r\n"


def test_valid_node_has_no_problems():
    pf = parse_node_file("nodes/aa-0001.md", node_text())
    assert pf.node is not None and pf.problems == []
    assert pf.node.created == dt.date(2026, 1, 2)


def test_missing_kind_is_an_error_but_node_survives():
    pf = parse_node_file("nodes/aa-0001.md", node_text(kind=None))
    assert pf.node is not None and pf.node.kind is None and pf.node.effective_kind == "point"
    assert any("missing `kind`" in m for m in messages(pf, "error"))


def test_id_must_match_filename_and_pattern():
    pf = parse_node_file("nodes/aa-0002.md", node_text(id="aa-1"))
    errs = messages(pf, "error")
    assert any("pattern" in m for m in errs) and any("filename" in m for m in errs)


def test_missing_id_falls_back_to_filename():
    pf = parse_node_file("nodes/aa-0001.md", node_text(id=None))
    assert pf.node.id == "aa-0001" and any("missing `id`" in m for m in messages(pf))


def test_invalid_yaml_is_a_problem_not_a_crash():
    pf = parse_node_file("nodes/aa-0001.md", "---\ntitle: a: b: [\n---\nBody\n")
    assert pf.node is None and "not valid YAML" in pf.problems[0].message


def test_no_frontmatter():
    pf = parse_node_file("nodes/aa-0001.md", "just text\n")
    assert pf.node is None and "no frontmatter" in pf.problems[0].message


def test_root_needs_status():
    pf = parse_node_file("nodes/aa-0001.md", node_text(status=None))
    assert any("needs a `status`" in m for m in messages(pf, "error"))


def test_question_needs_awaiting():
    pf = parse_node_file("nodes/aa-0001.md", node_text(kind="question"))
    assert any("awaiting" in m for m in messages(pf, "error"))


def test_bad_status_and_date():
    pf = parse_node_file("nodes/aa-0001.md", node_text(status="closed", created="12/01/2026"))
    errs = messages(pf, "error")
    assert any("status 'closed'" in m for m in errs) and any("not a YYYY-MM-DD" in m for m in errs)


def test_author_must_match_id_prefix():
    pf = parse_node_file("nodes/aa-0001.md", node_text(author="bb"))
    assert any("id prefix" in m for m in messages(pf, "error"))


def test_unquoted_parent_is_recovered_with_warning():
    pf = parse_node_file("nodes/aa-0002.md", node_text(id="aa-0002", status=None, parent="[[aa-0001|A point]]"))
    assert pf.node.parent_ids == ["aa-0001"]
    assert any("unquoted" in m for m in messages(pf, "warning"))
    assert messages(pf, "error") == []


def test_digest_last_activity_bold_label():
    d = parse_digest("aa-0001", "digests/aa-0001.md", "# D\n\n**Last activity:** 2026-09-06, round 2026-09-06-bb\n")
    assert d.last_activity_date == dt.date(2026, 9, 6) and d.last_activity_round == "2026-09-06-bb"


def test_digest_last_activity_heading():
    d = parse_digest("aa-0001", "digests/aa-0001.md", "# D\n\n## Last activity\n\n2026-10-01 (2026-10-01-bb)\n")
    assert d.last_activity_date == dt.date(2026, 10, 1)
