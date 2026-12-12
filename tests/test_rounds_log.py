import datetime as dt

from convotree.core import logfile
from convotree.core.rounds import choose_round, is_later, parse_round

D = dt.date(2026, 12, 12)


def test_round_ordering():
    assert is_later("2026-12-12-bb-b", "2026-12-12-bb")
    assert is_later("2026-12-13-bb", "2026-12-12-bb-c")
    assert not is_later("2026-12-01-bb", "2026-12-12-bb")
    assert is_later("2026-01-01-bb", None)
    assert not is_later("garbage", "2026-01-01-bb")


def test_parse_round():
    r = parse_round("2026-12-12-aa-c")
    assert r.initials == "aa" and r.suffix == 2 and str(r) == "2026-12-12-aa-c"
    assert parse_round("2026-12-12") is None


def test_choose_round_reuses_unpushed_today():
    assert choose_round(D, "aa", [], lambda p: True) == "2026-12-12-aa"
    existing = [("2026-12-12-aa", "nodes/aa-0001.md")]
    assert choose_round(D, "aa", existing, lambda p: False) == "2026-12-12-aa"
    assert choose_round(D, "aa", existing, lambda p: True) == "2026-12-12-aa-b"
    existing.append(("2026-12-12-aa-b", "nodes/aa-0002.md"))
    assert choose_round(D, "aa", existing, lambda p: p.endswith("0001.md")) == "2026-12-12-aa-b"


def test_log_line_formats_match_schema():
    assert logfile.park_line(D, "aa", "aa-0042", "A title") == "## [2026-12-12] park | aa | aa-0042 A title"
    assert logfile.unpark_line(D, "aa", "aa-0042", "A title") == "## [2026-12-12] unpark | aa | aa-0042 A title"
    assert logfile.resolve_proposed_line(D, "aa", "bb-0001", "Root", "aa-0050") == "## [2026-12-12] resolve PROPOSED | aa | bb-0001 Root | conclusion: aa-0050"
    assert logfile.resolve_agreed_line(D, "bb", "bb-0001", "Root") == "## [2026-12-12] resolve AGREED | bb | bb-0001 Root"
    assert logfile.resolve_declined_line(D, "bb", "bb-0001", "Root", "bb-0009") == "## [2026-12-12] resolve DECLINED | bb | bb-0001 Root | reply: bb-0009"
    assert logfile.catchup_line(D, "aa", ["2026-12-01-bb", "2026-12-01-bb-b"], 4) == "## [2026-12-12] catchup | aa | rounds seen: 2026-12-01-bb, 2026-12-01-bb-b | new nodes: 4 | fixed: 0"
    assert logfile.manual_line(D, "bb", ["bb-0003", "bb-0004"]) == "## [2026-12-12] manual | bb | bb-0003, bb-0004"


def test_titles_cannot_break_the_line_format():
    assert logfile.park_line(D, "aa", "aa-1", "a | b\nc") == "## [2026-12-12] park | aa | aa-1 a / b c"


def test_append_keeps_existing_text_and_line_endings():
    assert logfile.append_lines("# Log\n", ["x"]) == "# Log\nx\n"
    assert logfile.append_lines("# Log", ["x"]) == "# Log\nx\n"
    assert logfile.append_lines("# Log\r\n", ["x", "y"]) == "# Log\r\nx\r\ny\r\n"
    assert logfile.append_lines(None, ["x"]) == "x\n"


def test_parse_log_and_history():
    text = "# Log\n## [2026-01-01] reply COMPLETED | aa | 2026-01-01-aa | nodes: aa-0001 | links: 0 | frontier: 0 → 2\n## [2026-01-02] tend | report: x | fixes applied: 1\n"
    entries = logfile.parse_log(text)
    assert [e.event for e in entries] == ["reply COMPLETED", "tend"]
    assert entries[1].person is None
    assert logfile.frontier_history(entries) == [{"date": "2026-01-01", "person": "aa", "round": "2026-01-01-aa", "before": 0, "after": 2}]
