"""Round ids: `YYYY-MM-DD-<initials>`, with `-b`, `-c`, … for a second send that day."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

ROUND_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})-([a-z]{2})(?:-([b-z]))?$")


@dataclass(frozen=True)
class Round:
    date: dt.date
    initials: str
    suffix: int  # 0 for no suffix, 1 for -b, 2 for -c, …

    @property
    def key(self) -> tuple[dt.date, int]:
        return (self.date, self.suffix)

    def __str__(self) -> str:
        base = f"{self.date.isoformat()}-{self.initials}"
        return base if self.suffix == 0 else f"{base}-{chr(ord('a') + self.suffix)}"


def parse_round(text: str | None) -> Round | None:
    if not text:
        return None
    m = ROUND_RE.match(text.strip())
    if not m:
        return None
    try:
        date = dt.date.fromisoformat(m.group(1))
    except ValueError:
        return None
    suffix = ord(m.group(3)) - ord("a") if m.group(3) else 0
    return Round(date, m.group(2), suffix)


def round_key(text: str | None) -> tuple[dt.date, int] | None:
    r = parse_round(text)
    return r.key if r else None


def is_later(candidate: str | None, reference: str | None) -> bool:
    """True if round `candidate` is later than round `reference`.

    Rounds compare by date, then by suffix. A missing or unreadable reference
    means nothing has been seen yet, so every readable candidate is later.
    """
    ck = round_key(candidate)
    if ck is None:
        return False
    rk = round_key(reference)
    if rk is None:
        return True
    return ck > rk


def round_id(date: dt.date, initials: str, suffix: int = 0) -> str:
    return str(Round(date, initials, suffix))


def choose_round(
    today: dt.date,
    me: str,
    node_rounds: Iterable[tuple[str | None, str]],
    is_pushed: Callable[[str], bool],
) -> str:
    """Round id for a node written by hand today.

    Reuse today's round while any of its nodes is still unpushed (so one
    sitting is one round); once a round's nodes are all pushed it has been
    sent, so move on to the next suffix.

    `node_rounds` is (round, path) for every existing node.
    """
    by_round: dict[str, list[str]] = {}
    for rnd, path in node_rounds:
        if rnd:
            by_round.setdefault(rnd, []).append(path)
    for suffix in range(0, 25):
        candidate = round_id(today, me, suffix)
        paths = by_round.get(candidate)
        if not paths:
            return candidate
        if any(not is_pushed(p) for p in paths):
            return candidate
    return round_id(today, me, 25)
