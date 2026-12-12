"""Plain data types shared by the core modules. No I/O here."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

KINDS = ("point", "question", "answer", "conclusion", "aside")
STATUSES = ("open", "parked", "resolving", "resolved")
LINK_TYPES = ("duplicates", "see_also", "contradicts", "answers", "generalises", "resolves")

# Canonical frontmatter key order, from the schema. Used when the app has to
# insert a key that a file doesn't have yet, and when it writes a new node.
NODE_KEY_ORDER = (
    "id",
    "title",
    "aliases",
    "author",
    "kind",
    "parent",
    "status",
    "awaiting",
    "created",
    "round",
    "raw",
    "summary",
    "summary_by",
    "duplicates",
    "see_also",
    "contradicts",
    "answers",
    "generalises",
    "resolves",
    "agreed_by",
    "parked_by",
    "parked_on",
    "tags",
)

STATE_KEY_ORDER = ("person", "last_caught_up", "last_round_seen")


@dataclass(frozen=True)
class Link:
    """A wikilink: `[[target|display]]` or `[[target]]`."""

    target: str
    display: str | None = None


@dataclass
class Problem:
    path: str  # repo-relative, forward slashes
    severity: str  # "error" | "warning"
    message: str
    node_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "severity": self.severity,
            "message": self.message,
            "node_id": self.node_id,
        }


@dataclass
class Node:
    id: str
    path: str
    meta: dict[str, Any]
    body: str
    title: str
    author: str | None
    kind: str | None  # as written; None if missing or invalid
    parents: list[Link]
    status: str | None  # own status field, if valid
    awaiting: str | None
    created: dt.date | None
    round: str | None
    raw: str | None
    summary: str | None
    summary_by: str | None
    links: dict[str, list[Link]]  # typed links, keyed by LINK_TYPES
    agreed_by: list[str]
    parked_by: str | None
    parked_on: dt.date | None
    tags: list[str]
    body_links: list[Link]
    has_status_key: bool = False  # the file has a `status:` key, even if invalid
    problems: list[Problem] = field(default_factory=list)

    @property
    def effective_kind(self) -> str:
        """Kind used for frontier maths. A missing kind counts as `point`, so a
        hand-written reply with a typo still shows up on the frontier."""
        return self.kind if self.kind in KINDS else "point"

    @property
    def parent_ids(self) -> list[str]:
        return [link.target for link in self.parents]


@dataclass
class StateFile:
    person: str
    path: str
    exists: bool
    last_caught_up: dt.date | None = None
    last_round_seen: str | None = None
    problems: list[Problem] = field(default_factory=list)


@dataclass
class LogEntry:
    line_no: int
    date: dt.date | None
    event: str  # e.g. "reply COMPLETED", "park", "catchup"
    person: str | None
    fields: list[str]  # the ` | `-separated parts after the person
    raw: str


@dataclass
class Digest:
    root_id: str
    path: str
    text: str  # full file text
    body: str  # without frontmatter
    last_activity_date: dt.date | None
    last_activity_round: str | None
