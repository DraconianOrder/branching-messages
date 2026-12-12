"""Reading the conversation repo from disk.

Files are the source of truth. The reader keeps a throwaway cache keyed by
each file's (mtime, size) and re-parses only what changed, so every request
sees the files as they are now, whoever changed them.
"""

from __future__ import annotations

import hashlib
import threading
from dataclasses import dataclass, field
from pathlib import Path

from .logfile import parse_log
from .model import Digest, LogEntry, Problem, StateFile
from .parse import ParsedNodeFile, parse_digest, parse_node_file, parse_state_file


def read_text(path: Path) -> tuple[str, list[str]]:
    """Read a file as UTF-8 without touching line endings or a BOM."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8"), []
    except UnicodeDecodeError:
        return data.decode("utf-8", errors="replace"), ["file is not valid UTF-8; odd characters were replaced"]


def rel(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


@dataclass
class Snapshot:
    root: Path
    node_files: list[ParsedNodeFile]
    node_file_paths: list[str]  # every .md under nodes/, parseable or not
    states: dict[str, StateFile]
    log_text: str | None
    log_entries: list[LogEntry]
    digests: dict[str, Digest]
    fingerprint: str
    problems: list[Problem] = field(default_factory=list)  # problems not tied to a node file


class RepoReader:
    def __init__(self, root: Path, people: tuple[str, ...]):
        self.root = Path(root)
        self.people = people
        self._cache: dict[str, tuple[tuple[int, int], object]] = {}
        self._lock = threading.Lock()

    def _cached(self, path: Path, parse):
        key = rel(self.root, path)
        st = path.stat()
        sig = (st.st_mtime_ns, st.st_size)
        hit = self._cache.get(key)
        if hit and hit[0] == sig:
            return hit[1], sig
        value = parse(path, key)
        self._cache[key] = (sig, value)
        return value, sig

    def snapshot(self) -> Snapshot:
        with self._lock:
            return self._snapshot()

    def _snapshot(self) -> Snapshot:
        root = self.root
        problems: list[Problem] = []
        sigs: list[tuple[str, int, int]] = []

        if not root.is_dir():
            problems.append(Problem(str(root), "error", "the conversation repo folder doesn't exist (check repo_path in config.toml)"))
            return Snapshot(root, [], [], {}, None, [], {}, "missing", problems)

        # nodes/
        node_files: list[ParsedNodeFile] = []
        node_paths: list[str] = []
        nodes_dir = root / "nodes"
        if nodes_dir.is_dir():
            for p in sorted(nodes_dir.rglob("*.md")):
                if not p.is_file():
                    continue
                key = rel(root, p)
                node_paths.append(key)

                def parse(path: Path, key: str) -> ParsedNodeFile:
                    text, notes = read_text(path)
                    pf = parse_node_file(key, text)
                    nid = pf.node.id if pf.node else None
                    for n in notes:
                        pf.problems.append(Problem(key, "warning", n, nid))
                    if path.parent != nodes_dir:
                        pf.problems.append(Problem(key, "warning", "node files should sit directly in nodes/, not in a subfolder", nid))
                    return pf

                try:
                    pf, sig = self._cached(p, parse)
                except OSError as e:
                    problems.append(Problem(key, "error", f"couldn't read the file: {e}"))
                    continue
                sigs.append((key, *sig))
                node_files.append(pf)
        else:
            problems.append(Problem("nodes/", "error", "there is no nodes/ folder in the conversation repo"))

        # state/
        states: dict[str, StateFile] = {}
        for person in self.people:
            p = root / "state" / f"{person}.md"
            key = rel(root, p) if p.exists() else f"state/{person}.md"
            if p.is_file():

                def parse_state(path: Path, key: str, person=person) -> StateFile:
                    text, _ = read_text(path)
                    return parse_state_file(person, key, text)

                st, sig = self._cached(p, parse_state)
                sigs.append((key, *sig))
                states[person] = st
            else:
                states[person] = parse_state_file(person, key, None)
            problems.extend(states[person].problems)

        # log.md
        log_text = None
        log_entries: list[LogEntry] = []
        lp = root / "log.md"
        if lp.is_file():

            def parse_log_file(path: Path, key: str):
                text, _ = read_text(path)
                return text, parse_log(text)

            (log_text, log_entries), sig = self._cached(lp, parse_log_file)
            sigs.append(("log.md", *sig))

        # digests/
        digests: dict[str, Digest] = {}
        ddir = root / "digests"
        if ddir.is_dir():
            for p in sorted(ddir.glob("*.md")):
                key = rel(root, p)

                def parse_d(path: Path, key: str) -> Digest:
                    text, _ = read_text(path)
                    return parse_digest(path.stem, key, text)

                d, sig = self._cached(p, parse_d)
                sigs.append((key, *sig))
                digests[d.root_id] = d

        # drop cache entries for files that are gone
        live = {s[0] for s in sigs}
        for k in list(self._cache):
            if k not in live:
                del self._cache[k]

        h = hashlib.sha1()
        for k, a, b in sorted(sigs):
            h.update(f"{k}\0{a}\0{b}\n".encode())
        return Snapshot(root, node_files, node_paths, states, log_text, log_entries, digests, h.hexdigest()[:16], problems)
