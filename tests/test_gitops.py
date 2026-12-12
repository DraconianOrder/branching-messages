import pytest

from convotree import gitops


@pytest.mark.parametrize(
    "args",
    [
        ["reset", "--hard"],
        ["clean", "-fd"],
        ["push", "--force"],
        ["push", "-f"],
        ["push", "origin", "+main"],
        ["push", "--force-with-lease"],
        ["pull"],
        ["pull", "--rebase", "--ff-only"],
        ["commit", "--amend"],
        ["rebase", "main"],
        ["checkout", "."],
        ["branch", "-D", "x"],
    ],
)
def test_destructive_git_is_refused(args):
    with pytest.raises(ValueError):
        gitops._check(args)


@pytest.mark.parametrize(
    "args",
    [["pull", "--ff-only"], ["push"], ["push", "origin", "main"], ["add", "-A"], ["commit", "-m", "x"], ["ls-tree", "-r", "--name-only", "@{u}"], ["status", "--porcelain=v1"]],
)
def test_allowed_git(args):
    gitops._check(args)


def test_job_follow():
    job = gitops.Job("t")
    job.emit("a\n")
    job.emit("b")
    job.finish(True)
    assert [line for _, line in job.follow()] == ["a", "b"]
