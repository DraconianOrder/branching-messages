"""Tolerant parsing of node files, wikilinks, state files and digests.

Nothing here raises on bad input: problems are collected and returned, so a
malformed file can never take a view down.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from typing import Any

import yaml

from .model import KINDS, LINK_TYPES, STATUSES, Digest, Link, Node, Problem, StateFile

ID_RE = re.compile(r"^[a-z]{2}-\d{4,}$")
INITIALS_RE = re.compile(r"^[a-z]{2}$")
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+?)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")


# --------------------------------------------------------------------------- YAML


class _Loader(yaml.SafeLoader):
    """SafeLoader that only treats true/false as booleans.

    YAML 1.1 reads `no`, `on`, `yes`, `off`, `y`, `n` as booleans, which would
    turn someone's initials into False. Dates stay dates.
    """


_Loader.yaml_implicit_resolvers = {
    first: [(tag, rx) for tag, rx in resolvers if tag != "tag:yaml.org,2002:bool"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_Loader.add_implicit_resolver(
    "tag:yaml.org,2002:bool",
    re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
    list("tTfF"),
)


def load_yaml(text: str) -> Any:
    return yaml.load(text, Loader=_Loader)  # noqa: S506 - _Loader is a SafeLoader


# -------------------------------------------------------------------- frontmatter


@dataclass
class Split:
    """A file split into its frontmatter and body, keeping every byte.

    head + "".join(fm_lines) + close + body == original text.
    """

    head: str  # the opening `---` line, with any BOM and its line ending
    fm_lines: list[str]  # frontmatter lines, with their line endings
    close: str  # the closing `---` line, with its line ending (may be "" at EOF)
    body: str

    @property
    def fm_text(self) -> str:
        return "".join(self.fm_lines)

    def join(self) -> str:
        return self.head + "".join(self.fm_lines) + self.close + self.body

    @property
    def eol(self) -> str:
        return "\r\n" if self.head.endswith("\r\n") else "\n"


def split_frontmatter(text: str) -> Split | None:
    lines = text.splitlines(keepends=True)
    if not lines:
        return None
    if lines[0].lstrip("﻿").rstrip("\r\n").rstrip() != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i].rstrip("\r\n").rstrip() in ("---", "..."):
            return Split(lines[0], lines[1:i], lines[i], "".join(lines[i + 1 :]))
    return None


def detect_eol(text: str) -> str:
    i = text.find("\n")
    if i > 0 and text[i - 1] == "\r":
        return "\r\n"
    return "\n"


# ---------------------------------------------------------------------- wikilinks


def normalise_target(target: str) -> str:
    t = target.strip().replace("\\", "/")
    if "/" in t:
        t = t.rsplit("/", 1)[1]
    if t.lower().endswith(".md"):
        t = t[:-3]
    return t.strip()


def find_wikilinks(text: str) -> list[Link]:
    return [
        Link(normalise_target(m.group(1)), (m.group(2) or "").strip() or None)
        for m in WIKILINK_RE.finditer(text)
    ]


def extract_links(value: Any) -> tuple[list[Link], list[str]]:
    """Read a link-valued frontmatter field (parent or a typed link).

    Accepts a quoted wikilink, a list of them, a bare id, and also recovers the
    common hand-writing mistake of an unquoted `[[id|title]]`, which YAML reads
    as a nested list. Returns the links and a list of notes about the field.
    """
    links: list[Link] = []
    notes: list[str] = []

    def visit(v: Any, depth: int) -> None:
        if v is None:
            return
        if isinstance(v, str):
            found = find_wikilinks(v)
            if found:
                links.extend(found)
                return
            s = normalise_target(v)
            if not s:
                return
            if ID_RE.match(s):
                links.append(Link(s, None))
                notes.append(f"bare id {s!r}: write it as \"[[{s}|title]]\"")
            else:
                notes.append(f"{v!r} is not a wikilink")
            return
        if isinstance(v, list):
            if depth >= 1 and v and all(isinstance(x, str) and "[[" not in x for x in v):
                inner = ", ".join(x.strip() for x in v)
                target, _, display = inner.partition("|")
                target = normalise_target(target)
                if target:
                    links.append(Link(target, display.strip() or None))
                    notes.append(
                        f"unquoted wikilink [[{inner}]]: YAML needs quotes, "
                        f"write \"[[{inner}]]\""
                    )
                return
            for x in v:
                visit(x, depth + 1)
            return
        notes.append(f"unexpected value {v!r}")

    visit(value, 0)
    return links, notes


# ---------------------------------------------------------------------- helpers


def as_date(value: Any) -> dt.date | None:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip())
        except ValueError:
            return None
    return None


def as_str(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        s = value.strip()
        return s or None
    if isinstance(value, (dt.date, int, float)):
        return str(value)
    return None


def as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    if isinstance(value, list):
        out = []
        for x in value:
            s = as_str(x)
            if s:
                out.append(s)
        return out
    return []


# -------------------------------------------------------------------------- nodes


@dataclass
class ParsedNodeFile:
    path: str
    node: Node | None
    problems: list[Problem]


def parse_node_file(path: str, text: str) -> ParsedNodeFile:
    """Parse one file from nodes/. `path` is repo-relative with forward slashes."""
    stem = path.rsplit("/", 1)[-1]
    if stem.lower().endswith(".md"):
        stem = stem[:-3]
    problems: list[Problem] = []

    def err(msg: str, node_id: str | None = None) -> None:
        problems.append(Problem(path, "error", msg, node_id))

    def warn(msg: str, node_id: str | None = None) -> None:
        problems.append(Problem(path, "warning", msg, node_id))

    split = split_frontmatter(text)
    if split is None:
        err("no frontmatter: the file must start with a line of ---, the fields, and another ---")
        return ParsedNodeFile(path, None, problems)
    try:
        meta = load_yaml(split.fm_text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        where = f" (frontmatter line {mark.line + 1})" if mark is not None else ""
        problem = getattr(e, "problem", None) or str(e).splitlines()[0]
        err(f"frontmatter is not valid YAML{where}: {problem}")
        return ParsedNodeFile(path, None, problems)
    if meta is None:
        meta = {}
    if not isinstance(meta, dict):
        err("frontmatter is not a set of `key: value` fields")
        return ParsedNodeFile(path, None, problems)
    meta = {str(k): v for k, v in meta.items()}

    # id
    raw_id = as_str(meta.get("id"))
    if raw_id is None:
        if ID_RE.match(stem):
            node_id = stem
            err("missing `id` (using the filename)", node_id)
        else:
            err("missing `id`, and the filename is not an id either")
            return ParsedNodeFile(path, None, problems)
    else:
        node_id = raw_id
        if not ID_RE.match(node_id):
            err(f"id {node_id!r} doesn't match the pattern <initials>-<4 digits>, e.g. aa-0042", node_id)
        if node_id != stem:
            err(f"id {node_id!r} doesn't match the filename {stem!r}.md", node_id)

    def e(msg: str) -> None:
        err(msg, node_id)

    def w(msg: str) -> None:
        warn(msg, node_id)

    # title
    title = as_str(meta.get("title"))
    if title is None:
        e("missing `title`")

    # author
    author = as_str(meta.get("author"))
    if author is None:
        e("missing `author`")
    else:
        if not INITIALS_RE.match(author):
            e(f"author {author!r} should be two lowercase initials")
        prefix = node_id.split("-", 1)[0]
        if ID_RE.match(node_id) and author != prefix:
            e(f"author {author!r} doesn't match the id prefix {prefix!r}")

    # kind
    kind_raw = as_str(meta.get("kind"))
    kind: str | None
    if kind_raw is None:
        kind = None
        e("missing `kind` (one of " + ", ".join(KINDS) + "); treated as a point for now")
    elif kind_raw not in KINDS:
        kind = None
        e(f"kind {kind_raw!r} is not one of " + ", ".join(KINDS) + "; treated as a point for now")
    else:
        kind = kind_raw

    # parent
    parents: list[Link] = []
    if "parent" in meta and meta["parent"] not in (None, "", []):
        parents, notes = extract_links(meta["parent"])
        for n in notes:
            w(f"parent: {n}")
        if not parents:
            e("`parent` has no [[id|title]] link in it")
        if len(parents) > 2:
            w(f"{len(parents)} parents: the schema allows one, or two for a synthesis")
        seen: set[str] = set()
        deduped = []
        for p in parents:
            if p.target not in seen:
                seen.add(p.target)
                deduped.append(p)
        parents = deduped
        if any(p.target == node_id for p in parents):
            e("the node is its own parent")
            parents = [p for p in parents if p.target != node_id]

    # status
    has_status_key = "status" in meta
    status = as_str(meta.get("status"))
    if status is not None and status not in STATUSES:
        e(f"status {status!r} is not one of " + ", ".join(STATUSES))
        status = None
    parent_given = "parent" in meta and meta["parent"] not in (None, "", [])
    if not parent_given and status is None:
        e("a node with no parent is a branch root and needs a `status` (usually open)")

    # awaiting
    awaiting = as_str(meta.get("awaiting"))
    if kind == "question" and awaiting is None:
        e("a question needs `awaiting: <initials>` naming who owes the answer")
    if awaiting is not None and kind not in ("question", None):
        w(f"`awaiting` is set on a {kind}; only questions use it")

    # created / round
    created = None
    if "created" not in meta or meta.get("created") in (None, ""):
        e("missing `created`")
    else:
        created = as_date(meta.get("created"))
        if created is None:
            e(f"created {meta.get('created')!r} is not a YYYY-MM-DD date")
    rnd = as_str(meta.get("round"))
    if rnd is None:
        e("missing `round`")
    else:
        from .rounds import parse_round  # local import: rounds imports nothing from here

        pr = parse_round(rnd)
        if pr is None:
            w(f"round {rnd!r} doesn't look like YYYY-MM-DD-<initials>")
        elif author and pr.initials != author:
            w(f"round {rnd!r} belongs to {pr.initials!r}, but the author is {author!r}")

    # typed links
    links: dict[str, list[Link]] = {}
    for lt in LINK_TYPES:
        if lt in meta and meta[lt] not in (None, "", []):
            ls, notes = extract_links(meta[lt])
            for n in notes:
                w(f"{lt}: {n}")
            links[lt] = ls
        else:
            links[lt] = []
    if links["resolves"] and kind != "conclusion":
        w("`resolves` is only meaningful on a conclusion")
    if kind == "conclusion" and not links["resolves"]:
        w("a conclusion should name the branch root it resolves in `resolves`")

    agreed_by = as_str_list(meta.get("agreed_by"))
    if agreed_by and kind not in ("conclusion", None):
        w("`agreed_by` is only meaningful on a conclusion")

    parked_by = as_str(meta.get("parked_by"))
    parked_on = as_date(meta.get("parked_on"))
    if status == "parked" and (parked_by is None or parked_on is None):
        w("status is parked but `parked_by` or `parked_on` is blank")

    body = split.body
    body_links = find_wikilinks(body)

    node = Node(
        id=node_id,
        path=path,
        meta=meta,
        body=body,
        title=title or node_id,
        author=author,
        kind=kind,
        parents=parents,
        status=status,
        awaiting=awaiting,
        created=created,
        round=rnd,
        raw=as_str(meta.get("raw")),
        summary=as_str(meta.get("summary")),
        summary_by=as_str(meta.get("summary_by")),
        links=links,
        agreed_by=agreed_by,
        parked_by=parked_by,
        parked_on=parked_on,
        tags=as_str_list(meta.get("tags")),
        body_links=body_links,
        has_status_key=has_status_key,
        problems=problems,
    )
    return ParsedNodeFile(path, node, problems)


# ----------------------------------------------------------------------- state


def parse_state_file(person: str, path: str, text: str | None) -> StateFile:
    st = StateFile(person=person, path=path, exists=text is not None)
    if text is None:
        return st
    split = split_frontmatter(text)
    if split is None:
        st.problems.append(Problem(path, "error", "state file has no frontmatter"))
        return st
    try:
        meta = load_yaml(split.fm_text) or {}
    except yaml.YAMLError as e:
        st.problems.append(Problem(path, "error", f"state file frontmatter is not valid YAML: {e}"))
        return st
    if not isinstance(meta, dict):
        st.problems.append(Problem(path, "error", "state file frontmatter is not a mapping"))
        return st
    st.last_caught_up = as_date(meta.get("last_caught_up"))
    st.last_round_seen = as_str(meta.get("last_round_seen"))
    p = as_str(meta.get("person"))
    if p is not None and p != person:
        st.problems.append(Problem(path, "warning", f"person is {p!r} but the file is for {person!r}"))
    return st


# ---------------------------------------------------------------------- digests

_LAST_ACTIVITY_RE = re.compile(r"last activity", re.IGNORECASE)
_ROUND_IN_TEXT_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}-[a-z]{2}(?:-[b-z])?)\b")


def parse_digest(root_id: str, path: str, text: str) -> Digest:
    """Find the **Last activity** date and round in a digest.

    Digests have no frontmatter in the schema, so this reads the first line
    that mentions "Last activity" (as a bold label or a heading), plus the line
    after it when the label is a heading.
    """
    split = split_frontmatter(text)
    body = split.body if split else text
    meta: dict[str, Any] = {}
    if split:
        try:
            m = load_yaml(split.fm_text)
            if isinstance(m, dict):
                meta = m
        except yaml.YAMLError:
            pass
    date = None
    rnd = None
    for key in ("last_activity", "updated", "generated"):
        if key in meta:
            date = as_date(meta.get(key)) or date
    if "last_round" in meta:
        rnd = as_str(meta.get("last_round"))
    if date is None:
        lines = body.splitlines()
        for i, line in enumerate(lines):
            if _LAST_ACTIVITY_RE.search(line):
                window = line
                following = [x for x in lines[i + 1 : i + 4] if x.strip()][:1]
                if following:
                    window += " " + following[0]
                rm = _ROUND_IN_TEXT_RE.search(window)
                if rm:
                    rnd = rnd or rm.group(1)
                dm = DATE_RE.search(window)
                if dm:
                    date = as_date(dm.group(1))
                break
    return Digest(root_id, path, text, body, date, rnd)
