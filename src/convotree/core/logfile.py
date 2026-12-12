"""log.md: parsing, and formatting new lines in the schema's exact formats.

The app only ever appends to log.md.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable

from .model import LogEntry
from .parse import detect_eol

LINE_RE = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] (.+?)\s*$")
FRONTIER_RE = re.compile(r"frontier:\s*(\d+)\s*(?:→|->)\s*(\d+)")

_PERSONLESS_EVENTS = {"tend"}


def parse_log(text: str) -> list[LogEntry]:
    entries: list[LogEntry] = []
    for i, line in enumerate(text.splitlines(), start=1):
        m = LINE_RE.match(line)
        if not m:
            continue
        try:
            date = dt.date.fromisoformat(m.group(1))
        except ValueError:
            date = None
        parts = [p.strip() for p in m.group(2).split(" | ")]
        event = parts[0]
        if event in _PERSONLESS_EVENTS:
            person, fields = None, parts[1:]
        else:
            person = parts[1] if len(parts) > 1 else None
            fields = parts[2:]
        entries.append(LogEntry(i, date, event, person, fields, line))
    return entries


def frontier_history(entries: Iterable[LogEntry], last: int = 5) -> list[dict]:
    """Frontier size after each `reply COMPLETED`, the last `last` of them."""
    out = []
    for e in entries:
        if e.event != "reply COMPLETED":
            continue
        rnd = e.fields[0] if e.fields else None
        joined = " | ".join(e.fields)
        m = FRONTIER_RE.search(joined)
        if not m:
            continue
        out.append(
            {
                "date": e.date.isoformat() if e.date else None,
                "person": e.person,
                "round": rnd,
                "before": int(m.group(1)),
                "after": int(m.group(2)),
            }
        )
    return out[-last:] if last else out


# ------------------------------------------------------------------ formatting


def _clean(text: str) -> str:
    """Keep a field on one line and free of the ` | ` separator."""
    return " ".join(text.split()).replace(" | ", " / ")


def _line(date: dt.date, *parts: str) -> str:
    return f"## [{date.isoformat()}] " + " | ".join(parts)


def park_line(date: dt.date, who: str, node_id: str, title: str) -> str:
    return _line(date, "park", who, f"{node_id} {_clean(title)}")


def unpark_line(date: dt.date, who: str, node_id: str, title: str) -> str:
    return _line(date, "unpark", who, f"{node_id} {_clean(title)}")


def resolve_proposed_line(date: dt.date, who: str, root_id: str, title: str, conclusion_id: str) -> str:
    return _line(date, "resolve PROPOSED", who, f"{root_id} {_clean(title)}", f"conclusion: {conclusion_id}")


def resolve_agreed_line(date: dt.date, who: str, root_id: str, title: str) -> str:
    return _line(date, "resolve AGREED", who, f"{root_id} {_clean(title)}")


def resolve_declined_line(date: dt.date, who: str, root_id: str, title: str, reply_id: str) -> str:
    return _line(date, "resolve DECLINED", who, f"{root_id} {_clean(title)}", f"reply: {reply_id}")


def catchup_line(date: dt.date, who: str, rounds_seen: list[str], new_nodes: int, fixed: int = 0) -> str:
    seen = ", ".join(rounds_seen) if rounds_seen else "none"
    return _line(date, "catchup", who, f"rounds seen: {seen}", f"new nodes: {new_nodes}", f"fixed: {fixed}")


def manual_line(date: dt.date, who: str, ids: list[str]) -> str:
    return _line(date, "manual", who, ", ".join(ids))


def append_lines(existing: str | None, lines: list[str]) -> str:
    """The new full text of log.md with `lines` appended, in the file's own
    line-ending style. Nothing before the append point changes."""
    if not lines:
        return existing or ""
    if not existing:
        return "\n".join(lines) + "\n"
    eol = detect_eol(existing)
    prefix = existing
    if not prefix.endswith("\n"):
        prefix += eol
    return prefix + eol.join(lines) + eol
