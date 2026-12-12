"""Tree logic against the sample repo, plus small synthetic cases."""

import datetime as dt
from pathlib import Path

from conftest import TODAY, load

from convotree.core.repo import RepoReader
from convotree.core.tree import Conversation, Settings


def write_node(repo: Path, node_id: str, *, kind="point", parent=None, status=None, created="2026-01-01", awaiting=None, extra=""):
    lines = ["---", f"id: {node_id}", f"title: Node {node_id}", f"author: {node_id[:2]}", f"kind: {kind}"]
    if parent:
        if isinstance(parent, list):
            lines.append("parent:")
            lines += [f'  - "[[{p}]]"' for p in parent]
        else:
            lines.append(f'parent: "[[{parent}]]"')
    if status:
        lines.append(f"status: {status}")
    if awaiting:
        lines.append(f"awaiting: {awaiting}")
    lines += [f"created: {created}", f"round: {created}-{node_id[:2]}"]
    if extra:
        lines.append(extra)
    lines += ["---", "", f"Body of {node_id}.", ""]
    (repo / "nodes").mkdir(parents=True, exist_ok=True)
    (repo / "nodes" / f"{node_id}.md").write_text("\n".join(lines), encoding="utf-8")


def mini(tmp_path, settings=None) -> Conversation:
    s = settings or Settings("aa", "bb")
    return Conversation(RepoReader(tmp_path, s.people).snapshot(), s, TODAY)


# ------------------------------------------------------------------ fixture


def test_fixture_loads_all_nodes(conv):
    assert len(conv.nodes) == 34


def test_only_the_two_deliberate_problems_are_errors(conv):
    errors = sorted((p.path, p.message.split(" ")[0]) for p in conv.problems if p.severity == "error")
    assert errors == [("nodes/bb-0017.md", "parent"), ("nodes/bb-0018.md", "missing")]
    assert [p for p in conv.problems if p.severity == "warning"] == []


def test_frontier(conv):
    assert set(conv.frontier()) == {"aa-0009", "bb-0012", "aa-0015", "aa-0016", "bb-0016", "bb-0017", "bb-0018"}


def test_aside_child_leaves_parent_on_frontier(conv):
    # aa-0015's only child is the aside bb-0015
    assert [conv.nodes[c].kind for c in conv.children["aa-0015"]] == ["aside"]
    assert conv.is_open_leaf("aa-0015")
    assert not conv.is_open_leaf("bb-0015")  # asides never count


def test_question_answered_by_link_leaves_frontier(conv):
    assert conv.children.get("aa-0010", []) == []
    assert conv.answered_via_link("aa-0010") == ["bb-0011"]
    assert not conv.is_open_leaf("aa-0010")


def test_conclusions_never_count(conv):
    assert not conv.is_open_leaf("bb-0014")


def test_effective_status(conv):
    eff = conv.eff_status
    assert eff["aa-0002"] == eff["aa-0013"] == eff["bb-0014"] == "resolving"
    assert eff["bb-0002"] == eff["bb-0005"] == "resolved"
    assert eff["aa-0008"] == eff["bb-0009"] == eff["aa-0014"] == "parked"
    assert eff["aa-0007"] == "open"  # sibling of the parked subtree


def test_parked_subtree_is_its_own_branch(conv):
    assert conv.branch_root_of["aa-0014"] == "aa-0008"
    assert conv.branch_root_of["aa-0011"] == "aa-0001"


def test_synthesis_has_two_parents(conv):
    assert conv.parents["bb-0013"] == ["aa-0011", "aa-0012"]
    assert "bb-0013" in conv.children["aa-0011"] and "bb-0013" in conv.children["aa-0012"]
    assert conv.eff_status["bb-0013"] == "open"
    assert conv.branch_root_of["bb-0013"] == "aa-0001"  # first parent wins a tie


def test_deep_branch(conv):
    assert conv.depth("aa-0016") >= 6


def test_awaiting(conv):
    assert conv.awaiting("aa") == ["bb-0012"]
    # aa-0005 answered by a child, aa-0010 answered by a link, aa-0014 is parked
    assert conv.awaiting("bb") == ["aa-0015"]


def test_conclusions_awaiting(conv):
    assert conv.conclusions_awaiting("aa") == ["bb-0014"]
    assert conv.conclusions_awaiting("bb") == []


def test_new_since_last_seen(conv):
    assert conv.new_since_seen() == ["bb-0014", "bb-0015", "bb-0016", "bb-0017", "bb-0018"]
    assert conv.rounds_after_seen() == ["2026-11-29-bb", "2026-11-29-bb-b"]
    assert conv.latest_round_of("bb") == "2026-11-29-bb-b"


def test_dormant(conv):
    d = conv.dormant()
    assert [x["root"] for x in d] == ["aa-0006"]
    assert d[0]["last_activity"] == dt.date(2026, 8, 16)


def test_dormant_threshold_is_configurable(settings):
    from conftest import FIXTURE

    settings.dormant_weeks = 1  # the newest nodes are 13 days old
    assert {x["root"] for x in load(FIXTURE, settings).dormant()} == {"aa-0001", "aa-0006", "bb-0010", "bb-0016", "bb-0017"}
    settings.dormant_weeks = 3
    assert {x["root"] for x in load(FIXTURE, settings).dormant()} == {"aa-0006"}


def test_frontier_history(conv):
    h = conv.frontier_history()
    assert [x["after"] for x in h] == [5, 6, 5, 6, 5]
    assert h[-1]["round"] == "2026-11-29-bb"


def test_next_id(conv):
    assert conv.next_id("aa") == "aa-0017"
    assert conv.next_id("bb") == "bb-0019"


def test_backlinks(conv):
    assert ("bb-0011", "answers") in conv.backlinks["aa-0010"]
    assert ("bb-0016", "duplicates") in conv.backlinks["aa-0016"]
    assert ("aa-0012", "see_also") in conv.backlinks["bb-0004"]
    assert ("aa-0013", "contradicts") in conv.backlinks["bb-0003"]
    assert ("aa-0016", "generalises") in conv.backlinks["aa-0012"]
    assert ("bb-0014", "resolves") in conv.backlinks["aa-0002"]


def test_unattached_node_counts_as_open(conv):
    assert "bb-0017" in conv.unattached
    assert conv.eff_status["bb-0017"] == "open" and conv.is_open_leaf("bb-0017")


def test_digest_staleness(conv):
    stale = conv.digest_info("aa-0001")
    assert stale["stale"] is True and "aa-0011" in stale["newer_nodes"]
    fresh = conv.digest_info("aa-0002")
    assert fresh["stale"] is False
    assert conv.digest_info("bb-0010") is None


def test_fanout(conv):
    assert conv.new_branch_starts("2026-08-16-aa") == ["aa-0008", "aa-0010"]
    assert conv.new_branch_starts("2026-11-29-bb") == ["bb-0016"]


# --------------------------------------------------------------- synthetic


def test_two_parent_rule_open_wins(tmp_path):
    write_node(tmp_path, "aa-0001", status="open")
    write_node(tmp_path, "aa-0002", status="parked")
    write_node(tmp_path, "aa-0003", status="resolved")
    write_node(tmp_path, "bb-0001", parent=["aa-0002", "aa-0001"])
    write_node(tmp_path, "bb-0002", parent=["aa-0002", "aa-0003"])
    c = mini(tmp_path)
    assert c.eff_status["bb-0001"] == "open" and c.branch_root_of["bb-0001"] == "aa-0001"
    assert c.dominant_parent["bb-0001"] == "aa-0001"
    assert c.eff_status["bb-0002"] == "parked"  # parked beats resolved


def test_two_parent_rule_resolving_beats_parked(tmp_path):
    write_node(tmp_path, "aa-0001", status="parked")
    write_node(tmp_path, "aa-0002", status="resolving")
    write_node(tmp_path, "bb-0001", parent=["aa-0001", "aa-0002"])
    assert mini(tmp_path).eff_status["bb-0001"] == "resolving"


def test_status_mid_tree_splits_subtree(tmp_path):
    write_node(tmp_path, "aa-0001", status="open")
    write_node(tmp_path, "bb-0001", parent="aa-0001", status="parked")
    write_node(tmp_path, "aa-0002", parent="bb-0001")
    c = mini(tmp_path)
    assert c.eff_status["aa-0002"] == "parked" and c.branch_root_of["aa-0002"] == "bb-0001"
    assert c.frontier() == []
    assert not c.is_open_leaf("aa-0001")  # it has a child, even a parked one


def test_parent_cycle_is_broken_not_fatal(tmp_path):
    write_node(tmp_path, "aa-0001", parent="bb-0001")
    write_node(tmp_path, "bb-0001", parent="aa-0001")
    c = mini(tmp_path)
    assert any("loop" in p.message for p in c.problems)
    assert set(c.eff_status) == {"aa-0001", "bb-0001"}


def test_id_collision(tmp_path):
    write_node(tmp_path, "aa-0001", status="open")
    (tmp_path / "nodes" / "copy.md").write_text((tmp_path / "nodes" / "aa-0001.md").read_text(), encoding="utf-8")
    c = mini(tmp_path)
    assert any("already used" in p.message for p in c.problems)
    assert len(c.nodes) == 1


def test_broken_typed_link_is_an_error(tmp_path):
    write_node(tmp_path, "aa-0001", status="open", extra='see_also: ["[[bb-0099|gone]]"]')
    c = mini(tmp_path)
    assert any("see_also: [[bb-0099]]" in p.message for p in c.problems)


def test_question_with_answer_child_not_awaiting(tmp_path):
    write_node(tmp_path, "aa-0001", kind="question", status="open", awaiting="bb")
    assert mini(tmp_path).awaiting("bb") == ["aa-0001"]
    write_node(tmp_path, "bb-0001", kind="answer", parent="aa-0001")
    assert mini(tmp_path).awaiting("bb") == []


def test_next_id_counts_unparseable_files(tmp_path):
    write_node(tmp_path, "aa-0001", status="open")
    (tmp_path / "nodes" / "aa-0007.md").write_text("garbage", encoding="utf-8")
    assert mini(tmp_path).next_id("aa") == "aa-0008"


def test_missing_state_means_everything_is_new(tmp_path):
    write_node(tmp_path, "bb-0001", status="open")
    assert mini(tmp_path).new_since_seen() == ["bb-0001"]


def test_missing_repo_folder_is_a_problem(tmp_path):
    c = mini(tmp_path / "nope")
    assert c.nodes == {} and "doesn't exist" in c.problems[0].message
