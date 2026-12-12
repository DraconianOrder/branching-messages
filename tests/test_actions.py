import datetime as dt

import pytest
from conftest import TODAY, load

from convotree.core.actions import ActionError, Actions, FileChange, NewNodeSpec, NotAllowed, PlanConflict, apply_plan, check_allowed
from convotree.core.parse import load_yaml, split_frontmatter

NOW = dt.datetime(2026, 12, 12, 14, 5)


def actions(repo, settings, **kw):
    return Actions(load(repo, settings), repo, NOW, **kw)


def log_tail(repo, n=1):
    return (repo / "log.md").read_text(encoding="utf-8").splitlines()[-n:]


def fm(path):
    return load_yaml(split_frontmatter(path.read_text(encoding="utf-8")).fm_text)


def test_park_and_unpark(repo_copy, settings):
    plan = actions(repo_copy, settings).park("aa-0007")
    assert [c.path for c in plan.changes] == ["nodes/aa-0007.md", "log.md"]
    assert any("splits aa-0007" in w for w in plan.warnings)
    apply_plan(repo_copy, plan, "aa")
    c = load(repo_copy, settings)
    assert c.nodes["aa-0007"].status == "parked" and c.eff_status["aa-0011"] == "parked"
    assert "bb-0012" not in c.frontier() and c.awaiting("aa") == []
    assert log_tail(repo_copy) == ["## [2026-12-12] park | aa | aa-0007 Observer-dependence is fine for thermodynamics"]

    apply_plan(repo_copy, actions(repo_copy, settings).unpark("aa-0007"), "aa")
    m = fm(repo_copy / "nodes" / "aa-0007.md")
    assert m["status"] == "open" and m["parked_by"] is None and m["parked_on"] is None
    assert log_tail(repo_copy)[0].startswith("## [2026-12-12] unpark | aa | aa-0007")


def test_cannot_park_twice_or_a_resolved_root(repo_copy, settings):
    a = actions(repo_copy, settings)
    with pytest.raises(ActionError):
        a.park("aa-0008")
    with pytest.raises(ActionError):
        a.park("bb-0002")
    with pytest.raises(ActionError):
        a.unpark("aa-0007")


def test_plan_conflict_when_file_changes(repo_copy, settings):
    plan = actions(repo_copy, settings).park("aa-0007")
    p = repo_copy / "nodes" / "aa-0007.md"
    p.write_text(p.read_text(encoding="utf-8") + "\nedited elsewhere\n", encoding="utf-8")
    before_log = (repo_copy / "log.md").read_bytes()
    with pytest.raises(PlanConflict):
        apply_plan(repo_copy, plan, "aa")
    assert (repo_copy / "log.md").read_bytes() == before_log


def test_agree_resolves_branch(repo_copy, settings):
    plan = actions(repo_copy, settings).agree("bb-0014")
    assert sorted(c.path for c in plan.changes) == ["log.md", "nodes/aa-0002.md", "nodes/bb-0014.md"]
    apply_plan(repo_copy, plan, "aa")
    assert fm(repo_copy / "nodes" / "bb-0014.md")["agreed_by"] == ["bb", "aa"]
    assert fm(repo_copy / "nodes" / "aa-0002.md")["status"] == "resolved"
    assert log_tail(repo_copy) == ["## [2026-12-12] resolve AGREED | aa | aa-0002 Proof by contradiction is non-constructive"]
    assert load(repo_copy, settings).conclusions_awaiting("aa") == []


def test_agree_rejects_non_conclusions_and_repeats(repo_copy, settings):
    a = actions(repo_copy, settings)
    with pytest.raises(ActionError):
        a.agree("bb-0012")
    with pytest.raises(ActionError):
        a.agree("bb-0005")  # aa already agreed


def test_mark_seen(repo_copy, settings):
    plan = actions(repo_copy, settings).mark_seen()
    apply_plan(repo_copy, plan, "aa")
    assert (repo_copy / "state" / "aa.md").read_text(encoding="utf-8") == "---\nperson: aa\nlast_caught_up: 2026-12-12\nlast_round_seen: 2026-11-29-bb-b\n---\n"
    assert log_tail(repo_copy) == ["## [2026-12-12] catchup | aa | rounds seen: 2026-11-29-bb, 2026-11-29-bb-b | new nodes: 5 | fixed: 0"]
    assert load(repo_copy, settings).new_since_seen() == []


def test_mark_seen_creates_missing_state(repo_copy, settings):
    (repo_copy / "state" / "aa.md").unlink()
    plan = actions(repo_copy, settings).mark_seen()
    assert plan.changes[0].op == "create"
    apply_plan(repo_copy, plan, "aa")
    assert fm(repo_copy / "state" / "aa.md")["last_round_seen"] == "2026-11-29-bb-b"


def test_new_answer_node(repo_copy, settings):
    spec = NewNodeSpec(title="The past hypothesis breaks the symmetry", kind="answer", parents=["bb-0012"], body="Low entropy at the Big Bang.\n\n$$S_0 \\ll S_{max}$$")
    plan = actions(repo_copy, settings).new_node(spec)
    assert plan.result["node_id"] == "aa-0017" and plan.result["round"] == "2026-12-12-aa"
    apply_plan(repo_copy, plan, "aa")
    text = (repo_copy / "nodes" / "aa-0017.md").read_text(encoding="utf-8")
    assert 'parent: "[[bb-0012|Why does coarse-graining pick a time direction?]]"' in text
    assert text.endswith("$$S_0 \\ll S_{max}$$\n")
    c = load(repo_copy, settings)
    assert c.problems_for("aa-0017") == []
    assert c.awaiting("aa") == [] and "aa-0017" in c.frontier()
    assert log_tail(repo_copy) == ["## [2026-12-12] manual | aa | aa-0017"]


def test_new_question_defaults_awaiting_them(repo_copy, settings):
    plan = actions(repo_copy, settings).new_node(NewNodeSpec(title="What about quantum?", kind="question", parents=["aa-0016"], body="Q?"))
    apply_plan(repo_copy, plan, "aa")
    assert load(repo_copy, settings).awaiting("bb")[-1] == "aa-0017"


def test_new_root_gets_status_open(repo_copy, settings):
    plan = actions(repo_copy, settings).new_node(NewNodeSpec(title="Inflation is a tax", kind="point", body="Discuss."))
    apply_plan(repo_copy, plan, "aa")
    c = load(repo_copy, settings)
    assert c.nodes["aa-0017"].status == "open" and c.problems_for("aa-0017") == []


def test_new_synthesis_and_typed_links(repo_copy, settings):
    spec = NewNodeSpec(title="Both threads are about feedback", kind="point", parents=["aa-0016", "bb-0016"], body="x", links={"see_also": ["aa-0006"], "duplicates": []})
    apply_plan(repo_copy, actions(repo_copy, settings).new_node(spec), "aa")
    c = load(repo_copy, settings)
    assert c.parents["aa-0017"] == ["aa-0016", "bb-0016"]
    assert ("aa-0017", "see_also") in c.backlinks["aa-0006"]


def test_new_conclusion_sets_root_resolving(repo_copy, settings):
    spec = NewNodeSpec(title="Coarse-graining plus a past hypothesis", kind="conclusion", parents=["bb-0012"], body="Shall we stop here?")
    plan = actions(repo_copy, settings).new_node(spec)
    apply_plan(repo_copy, plan, "aa")
    c = load(repo_copy, settings)
    assert c.nodes["aa-0001"].status == "resolving"
    assert c.nodes["aa-0017"].agreed_by == ["aa"]
    assert c.conclusions_awaiting("bb") == ["aa-0017"]
    assert log_tail(repo_copy, 2) == [
        "## [2026-12-12] resolve PROPOSED | aa | aa-0001 Entropy measures missing information | conclusion: aa-0017",
        "## [2026-12-12] manual | aa | aa-0017",
    ]


def test_reply_to_conclusion_declines(repo_copy, settings):
    spec = NewNodeSpec(title="Not yet: contradiction hides information", kind="point", parents=["bb-0014"], body="I'm not ready to close this.")
    plan = actions(repo_copy, settings).new_node(spec)
    apply_plan(repo_copy, plan, "aa")
    assert fm(repo_copy / "nodes" / "aa-0002.md")["status"] == "open"
    assert "## [2026-12-12] resolve DECLINED | aa | aa-0002 Proof by contradiction is non-constructive | reply: aa-0017" in log_tail(repo_copy, 2)


def test_reply_to_conclusion_without_declining(repo_copy, settings):
    spec = NewNodeSpec(title="One small note", kind="point", parents=["bb-0014"], body="x", decline=False)
    plan = actions(repo_copy, settings).new_node(spec)
    assert [c.path for c in plan.changes] == ["nodes/aa-0017.md", "log.md"]


def test_new_node_validation(repo_copy, settings):
    a = actions(repo_copy, settings)
    with pytest.raises(ActionError):
        a.new_node(NewNodeSpec(title="", kind="point", body="x"))
    with pytest.raises(ActionError):
        a.new_node(NewNodeSpec(title="t", kind="rant", body="x"))
    with pytest.raises(ActionError):
        a.new_node(NewNodeSpec(title="t", kind="point", body="x", parents=["zz-9999"]))
    with pytest.raises(ActionError):
        a.new_node(NewNodeSpec(title="t", kind="answer", body="x"))
    with pytest.raises(ActionError):
        a.new_node(NewNodeSpec(title="t", kind="point", body="   "))


def test_title_with_special_characters(repo_copy, settings):
    title = 'Is "free will": a #myth, really?'
    apply_plan(repo_copy, actions(repo_copy, settings).new_node(NewNodeSpec(title=title, kind="point", parents=["aa-0009"], body="x")), "aa")
    c = load(repo_copy, settings)
    assert c.nodes["aa-0017"].title == title and c.problems_for("aa-0017") == []


def test_round_moves_on_once_pushed(repo_copy, settings):
    apply_plan(repo_copy, actions(repo_copy, settings).new_node(NewNodeSpec(title="One", kind="point", parents=["aa-0009"], body="x")), "aa")
    assert actions(repo_copy, settings, is_pushed=lambda p: False).default_round() == "2026-12-12-aa"
    assert actions(repo_copy, settings, is_pushed=lambda p: True).default_round() == "2026-12-12-aa-b"


def test_fanout_warning(repo_copy, settings):
    for t in ("One", "Two"):
        apply_plan(repo_copy, actions(repo_copy, settings).new_node(NewNodeSpec(title=t, kind="point", body="x")), "aa")
    plan = actions(repo_copy, settings).new_node(NewNodeSpec(title="Three", kind="point", body="x"))
    assert any("fan-out cap is 2" in w for w in plan.warnings)


def test_drafts(repo_copy, settings):
    (repo_copy / ".git" / "info").mkdir(parents=True)
    a = actions(repo_copy, settings)
    plan = a.save_draft("Replying to: [[bb-0012|Why?]]\n\nBecause of the past hypothesis: $S$ was low.", title="Re: time's arrow?")
    name = plan.result["name"]
    assert name == "2026-12-12 1405 Re time's arrow.md"
    assert [c.path for c in plan.changes] == [f"inbox/aa/{name}", ".git/info/exclude"]
    apply_plan(repo_copy, plan, "aa")
    text = (repo_copy / "inbox" / "aa" / name).read_text(encoding="utf-8")
    assert text.startswith("---\nauthor: aa\ncreated: 2026-12-12 14:05\nstatus: pending\n---\n\nReplying to:")
    assert "/inbox/" in (repo_copy / ".git" / "info" / "exclude").read_text(encoding="utf-8")

    # a second draft in the same minute gets a distinct name, and no second exclude line
    plan2 = actions(repo_copy, settings).save_draft("Another", title="Re: time's arrow?")
    assert plan2.result["name"].endswith("(2).md") and len(plan2.changes) == 1

    apply_plan(repo_copy, actions(repo_copy, settings).save_draft("Edited text", name=name), "aa")
    assert (repo_copy / "inbox" / "aa" / name).read_text(encoding="utf-8").endswith("---\n\nEdited text")

    apply_plan(repo_copy, actions(repo_copy, settings).delete_draft(name), "aa")
    assert not (repo_copy / "inbox" / "aa" / name).exists()


def test_draft_names_cannot_escape_the_inbox(repo_copy, settings):
    a = actions(repo_copy, settings)
    for bad in ("../x.md", "..\\x.md", "a/b.md", ".hidden.md", "x.txt"):
        with pytest.raises(ActionError):
            a.delete_draft(bad)


# ------------------------------------------------------------ ownership guard


def _node_change(repo, node_id, new_text):
    p = repo / "nodes" / f"{node_id}.md"
    return FileChange(f"nodes/{node_id}.md", "modify", p.read_bytes(), new_text.encode("utf-8"))


def test_guard_refuses_body_and_author_fields(repo_copy):
    text = (repo_copy / "nodes" / "bb-0012.md").read_text(encoding="utf-8")
    with pytest.raises(NotAllowed):
        check_allowed(_node_change(repo_copy, "bb-0012", text + "extra\n"), "aa")
    with pytest.raises(NotAllowed):
        check_allowed(_node_change(repo_copy, "bb-0012", text.replace("kind: question", "kind: point")), "aa")
    # allowed: status
    check_allowed(_node_change(repo_copy, "bb-0012", text.replace("awaiting: aa", "awaiting: aa\nstatus: parked")), "aa")


def test_guard_refuses_other_peoples_initials_in_agreed_by(repo_copy):
    text = (repo_copy / "nodes" / "bb-0014.md").read_text(encoding="utf-8")
    with pytest.raises(NotAllowed):
        check_allowed(_node_change(repo_copy, "bb-0014", text.replace("agreed_by: [bb]", "agreed_by: []")), "aa")
    check_allowed(_node_change(repo_copy, "bb-0014", text.replace("agreed_by: [bb]", "agreed_by: [bb, aa]")), "aa")


def test_guard_refuses_files_the_app_does_not_own(repo_copy):
    for path in ("raw/aa/x.md", "index.md", "digests/aa-0001.md", "CLAUDE.md", "state/bb.md", "inbox/bb/x.md", "templates/node.md"):
        with pytest.raises(NotAllowed):
            check_allowed(FileChange(path, "create", None, b"x"), "aa")
    with pytest.raises(NotAllowed):
        check_allowed(FileChange("nodes/bb-0099.md", "create", None, b"x"), "aa")
    with pytest.raises(NotAllowed):
        check_allowed(FileChange("nodes/aa-0001.md", "delete", b"x", None), "aa")


def test_guard_log_is_append_only(repo_copy):
    before = (repo_copy / "log.md").read_bytes()
    with pytest.raises(NotAllowed):
        check_allowed(FileChange("log.md", "append", before, before[:-10] + b"x\n"), "aa")
    check_allowed(FileChange("log.md", "append", before, before + b"x\n"), "aa")


def test_today_is_used_for_dates(repo_copy, settings):
    plan = actions(repo_copy, settings).park("aa-0009")
    assert "parked_on: 2026-12-12" in plan.changes[0].after.decode()
    assert TODAY.isoformat() in plan.changes[1].after.decode().splitlines()[-1]
