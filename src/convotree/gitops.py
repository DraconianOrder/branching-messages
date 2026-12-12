"""git and qmd, run as subprocesses in the conversation repo.

Only these git commands are ever run: status, diff, ls-tree, rev-parse,
fetch, pull --ff-only, add -A, commit, push. Never reset, clean, a force
push, rebase or anything that rewrites history.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

ALLOWED = {
    ("status",),
    ("diff",),
    ("ls-tree",),
    ("rev-parse",),
    ("fetch",),
    ("pull",),
    ("add",),
    ("commit",),
    ("push",),
    ("log",),
    ("rev-list",),
}
FORBIDDEN = {
    "pull": {"--rebase", "-r", "--force", "-f", "--no-ff", "--ff", "--autostash"},
    "push": {"--force", "-f", "--force-with-lease", "--force-if-includes", "--mirror", "--delete", "-d", "--prune", "--all", "--tags"},
    "commit": {"--amend", "--fixup", "--squash"},
    "fetch": {"--force", "-f", "--prune", "-p"},
}


class GitNotFound(Exception):
    pass


def git_exe() -> str | None:
    return shutil.which("git")


def qmd_exe() -> str | None:
    return shutil.which("qmd")


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"  # never hang waiting for a password prompt
    env["GIT_EDITOR"] = "true"
    env["GIT_LITERAL_PATHSPECS"] = "1"  # paths are file names, never patterns
    env["LC_ALL"] = env.get("LC_ALL", "C.UTF-8") if os.name != "nt" else env.get("LC_ALL", "")
    return env


def _check(args: list[str]) -> None:
    """Refuse anything but the allowed, non-destructive commands."""
    if not args or (args[0],) not in ALLOWED:
        raise ValueError(f"git {args[:1]} is not allowed")
    cmd, rest = args[0], args[1:]
    bad = FORBIDDEN.get(cmd, set()) & set(rest)
    if cmd == "push" and any(a.startswith("+") or a.startswith("--force") for a in rest):
        bad.add("force refspec")
    if cmd == "pull" and "--ff-only" not in rest:
        bad.add("pull without --ff-only")
    if bad:
        raise ValueError(f"git {' '.join(args)}: {', '.join(sorted(bad))} is not allowed")


def run_git(root: Path, *args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    exe = git_exe()
    if exe is None:
        raise GitNotFound("git isn't installed or isn't on PATH")
    _check(list(args))
    return subprocess.run(
        [exe, "-c", "core.quotepath=false", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_env(),
        timeout=timeout,
        stdin=subprocess.DEVNULL,
    )


def is_repo(root: Path) -> bool:
    if git_exe() is None or not root.is_dir():
        return False
    try:
        r = run_git(root, "rev-parse", "--is-inside-work-tree")
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def upstream_paths(root: Path, prefix: str = "nodes/") -> set[str] | None:
    """Paths under `prefix` in the upstream branch, or None if unknown."""
    try:
        r = run_git(root, "ls-tree", "-r", "--name-only", "@{u}", "--", prefix)
    except (GitNotFound, OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return {line.strip() for line in r.stdout.splitlines() if line.strip()}


def is_pushed_fn(root: Path):
    """A callable telling whether a repo path is in the upstream branch."""
    paths = upstream_paths(root)
    if paths is None:
        return lambda path: False
    return lambda path: path in paths


# ------------------------------------------------------------- streaming


@dataclass
class Job:
    """A running command whose output lines are kept for streaming."""

    title: str
    lines: list[str] = field(default_factory=list)
    done: bool = False
    ok: bool | None = None
    result: dict = field(default_factory=dict)
    _cond: threading.Condition = field(default_factory=threading.Condition)

    def emit(self, line: str) -> None:
        with self._cond:
            self.lines.append(line.rstrip("\r\n"))
            self._cond.notify_all()

    def finish(self, ok: bool, **result) -> None:
        with self._cond:
            self.done = True
            self.ok = ok
            self.result.update(result)
            self._cond.notify_all()

    def follow(self, start: int = 0, timeout: float = 15.0) -> Iterator[tuple[int, str | None]]:
        """Yield (index, line) as lines arrive; (index, None) as a keep-alive
        when nothing arrives for `timeout` seconds. Ends when the job is done."""
        i = start
        while True:
            with self._cond:
                if i >= len(self.lines) and not self.done:
                    self._cond.wait(timeout)
                if i < len(self.lines):
                    batch = self.lines[i:]
                elif self.done:
                    return
                else:
                    yield i, None
                    continue
            for line in batch:
                yield i, line
                i += 1


def stream_command(job: Job, argv: list[str], cwd: Path, label: str | None = None) -> int:
    """Run argv, sending each output line to the job. Returns the exit code."""
    job.emit(f"$ {label or ' '.join(argv)}")
    try:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_env(),
            bufsize=1,
        )
    except OSError as e:
        job.emit(f"couldn't run {argv[0]}: {e}")
        return 127
    assert proc.stdout is not None
    for line in proc.stdout:
        job.emit(line)
    return proc.wait()


def stream_git(job: Job, root: Path, *args: str) -> int:
    exe = git_exe()
    if exe is None:
        job.emit("git isn't installed or isn't on PATH.")
        return 127
    _check(list(args))
    return stream_command(job, [exe, "-c", "core.quotepath=false", *args], root, label="git " + " ".join(args))
