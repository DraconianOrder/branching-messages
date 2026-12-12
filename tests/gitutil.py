"""Helpers for tests that need a real git repo with a remote."""

import shutil
import subprocess
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "sample-repo"


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def configure(work: Path) -> None:
    git(work, "config", "user.name", "Test User")
    git(work, "config", "user.email", "test@example.invalid")
    git(work, "config", "core.autocrlf", "false")


def make_git_repo(tmp: Path) -> tuple[Path, Path]:
    """Working copy + bare remote, with the fixture committed and pushed."""
    remote = tmp / "remote.git"
    work = tmp / "conversation"
    shutil.copytree(FIXTURE, work)
    git(tmp, "init", "--bare", "-b", "main", str(remote))
    git(work, "init", "-b", "main")
    configure(work)
    git(work, "add", "-A")
    git(work, "commit", "-m", "fixture")
    git(work, "remote", "add", "origin", str(remote))
    git(work, "push", "-u", "origin", "main")
    return work, remote


def friend_clone(tmp: Path, remote: Path) -> Path:
    other = tmp / "friend"
    git(tmp, "clone", str(remote), str(other))
    configure(other)
    return other
