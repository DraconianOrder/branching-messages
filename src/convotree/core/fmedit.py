"""Targeted frontmatter edits that keep everything else byte-for-byte.

The app never re-serialises YAML. It changes or inserts only the lines of the
fields it owns (status, parked_by, parked_on, agreed_by, and the fields of
state/<me>.md). Key order, comments, quoting, indentation, line endings, a
BOM and the body are left exactly as they were.

After every edit the old and new frontmatter are parsed and compared: if any
field other than the intended ones differs, or the intended ones didn't come
out as expected, the edit is refused with FrontmatterEditError.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import yaml

from .model import NODE_KEY_ORDER
from .parse import Split, load_yaml, split_frontmatter

KEY_LINE_RE = re.compile(r"^([A-Za-z_][\w-]*)[ \t]*:(.*?)(\r?\n)?$", re.S)
PLAIN_SAFE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._/()-]*$")


class FrontmatterEditError(Exception):
    pass


@dataclass
class _Key:
    name: str
    start: int  # index of the key line in fm_lines
    end: int  # one past the last continuation line


def _scan_keys(fm_lines: list[str]) -> list[_Key]:
    keys: list[_Key] = []
    for i, line in enumerate(fm_lines):
        if line[:1] in (" ", "\t", "-", "#") or not line.strip():
            continue
        m = KEY_LINE_RE.match(line)
        if m:
            keys.append(_Key(m.group(1), i, i + 1))
    for idx, k in enumerate(keys):
        nxt = keys[idx + 1].start if idx + 1 < len(keys) else len(fm_lines)
        end = k.start + 1
        for j in range(k.start + 1, nxt):
            line = fm_lines[j]
            if line[:1] in (" ", "\t") or line.startswith("-"):
                if line.strip():
                    end = j + 1
            elif line.strip() == "":
                continue
            else:
                break
        k.end = end
    return keys


def _split_value(rest: str) -> tuple[str, str | None, int | None]:
    """Split the text after `key:` into (value, comment, comment_offset).

    A comment starts at a `#` that follows whitespace and is outside quotes.
    """
    quote: str | None = None
    i = 0
    while i < len(rest):
        ch = rest[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#" and (i == 0 or rest[i - 1] in " \t"):
            return rest[:i].strip(), rest[i:], i
        i += 1
    return rest.strip(), None, None


def yaml_scalar(value: str | None) -> str:
    """Format a string so YAML reads it back unchanged. Plain if safe, else
    double-quoted. Empty/None gives an empty value."""
    if value is None or value == "":
        return ""
    if PLAIN_SAFE_RE.match(value) and not value.endswith(" "):
        try:
            if load_yaml(f"k: {value}") == {"k": value}:
                return value
        except yaml.YAMLError:
            pass
    out = ['"']
    for ch in value:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ord(ch) < 0x20:
            out.append(f"\\x{ord(ch):02x}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _render_line(key: str, value_text: str, old_rest: str | None, eol: str) -> str:
    """`key: value` keeping a trailing comment at its old column if possible."""
    head = f"{key}:" + (f" {value_text}" if value_text else "")
    if old_rest is not None:
        _, comment, offset = _split_value(old_rest)
        if comment is not None and offset is not None:
            col = len(key) + 1 + offset
            pad = max(1, col - len(head))
            head = head + " " * pad + comment.rstrip("\r\n")
    return head + eol


@dataclass
class _Op:
    kind: str  # "set" | "add"
    key: str
    value: Any


class FrontmatterEditor:
    """Collects edits to one file's frontmatter, then applies and verifies them."""

    def __init__(self, text: str, key_order: Sequence[str] = NODE_KEY_ORDER):
        split = split_frontmatter(text)
        if split is None:
            raise FrontmatterEditError("the file has no frontmatter block")
        self.text = text
        self.split = split
        self.key_order = list(key_order)
        self.ops: list[_Op] = []

    def set(self, key: str, value: str | None) -> FrontmatterEditor:
        """Set a scalar field. None or "" leaves the value blank (`key:`)."""
        self.ops.append(_Op("set", key, value))
        return self

    def add_to_list(self, key: str, item: str) -> FrontmatterEditor:
        """Add an item to a list field such as agreed_by, if it isn't there."""
        self.ops.append(_Op("add", key, item))
        return self

    # ---------------------------------------------------------------- apply

    def apply(self) -> str:
        split = self.split
        eol = _fm_eol(split)
        lines = list(split.fm_lines)
        try:
            old_meta = load_yaml(split.fm_text) or {}
        except yaml.YAMLError as e:
            raise FrontmatterEditError(f"the frontmatter isn't valid YAML, so the app won't edit it: {e}") from e
        if not isinstance(old_meta, dict):
            raise FrontmatterEditError("the frontmatter isn't a set of key: value fields")

        expected = dict(old_meta)
        for op in self.ops:
            keys = {k.name: k for k in _scan_keys(lines)}
            if op.kind == "set":
                new_line = None
                k = keys.get(op.key)
                value_text = yaml_scalar(op.value) if not _is_date_text(op.value) else op.value
                if k is not None:
                    m = KEY_LINE_RE.match(lines[k.start])
                    old_rest = m.group(2) if m else None
                    new_line = _render_line(op.key, value_text, old_rest, _line_eol(lines[k.start], eol))
                    lines[k.start : k.end] = [new_line]
                else:
                    new_line = _render_line(op.key, value_text, None, eol)
                    lines.insert(self._insert_index(lines, op.key), new_line)
                expected[op.key] = (load_yaml(f"k: {value_text}") or {}).get("k") if value_text else None
            elif op.kind == "add":
                cur_list = _as_list(expected.get(op.key))
                if op.value in cur_list:
                    continue
                lines = self._add_item(lines, keys.get(op.key), op.key, op.value, eol)
                expected[op.key] = cur_list + [op.value]
            else:  # pragma: no cover
                raise FrontmatterEditError(f"unknown op {op.kind}")

        new_fm = "".join(lines)
        new_text = split.head + new_fm + split.close + split.body
        self._verify(old_meta, expected, new_text)
        return new_text

    # ------------------------------------------------------------- helpers

    def _insert_index(self, lines: list[str], key: str) -> int:
        keys = _scan_keys(lines)
        if key in self.key_order:
            pos = self.key_order.index(key)
            before = [k for k in keys if k.name in self.key_order and self.key_order.index(k.name) < pos]
            if before:
                return max(k.end for k in before)
            after = [k for k in keys if k.name in self.key_order and self.key_order.index(k.name) > pos]
            if after:
                return min(k.start for k in after)
        # unknown key, or nothing to anchor on: append after the last field
        return max((k.end for k in keys), default=len(lines))

    def _add_item(self, lines: list[str], k: _Key | None, key: str, item: str, eol: str) -> list[str]:
        item_text = yaml_scalar(item)
        if k is None:
            lines.insert(self._insert_index(lines, key), f"{key}: [{item_text}]{eol}")
            return lines
        m = KEY_LINE_RE.match(lines[k.start])
        rest = m.group(2) if m else ""
        line_eol = _line_eol(lines[k.start], eol)
        value, comment, _ = _split_value(rest)
        if k.end > k.start + 1 and value == "":
            # block list: copy the last item's indentation
            last = lines[k.end - 1]
            indent = re.match(r"^([ \t]*-[ \t]*)", last)
            prefix = indent.group(1) if indent else "  - "
            lines.insert(k.end, f"{prefix}{item_text}{_line_eol(last, eol)}")
            return lines
        if value.startswith("[") and value.endswith("]"):
            inner = value[1:-1].strip()
            if inner:
                quote = inner[0] if inner[0] in "\"'" else ""
                text = f"{quote}{item}{quote}" if quote and not any(c in item for c in "\"'\\") else item_text
                new_value = f"[{inner}, {text}]"
            else:
                new_value = f"[{item_text}]"
        elif value == "":
            new_value = f"[{item_text}]"
        else:
            # a single scalar written where a list belongs
            new_value = f"[{value}, {item_text}]"
        lines[k.start] = _render_line(key, new_value, rest, line_eol)
        return lines

    def _verify(self, old_meta: dict, expected: dict, new_text: str) -> None:
        new_split = split_frontmatter(new_text)
        if new_split is None:
            raise FrontmatterEditError("internal error: the edit broke the frontmatter fences")
        if new_split.body != self.split.body or new_split.head != self.split.head:
            raise FrontmatterEditError("internal error: the edit would have changed the body")
        try:
            new_meta = load_yaml(new_split.fm_text) or {}
        except yaml.YAMLError as e:
            raise FrontmatterEditError(f"internal error: the edit produced invalid YAML: {e}") from e
        if new_meta != expected:
            changed = sorted(k for k in set(new_meta) | set(expected) if new_meta.get(k) != expected.get(k))
            raise FrontmatterEditError(f"internal error: the edit would have changed other fields: {', '.join(changed)}")
        old_order = [k for k in old_meta]
        new_order = [k for k in new_meta if k in old_meta]
        if old_order != new_order:
            raise FrontmatterEditError("internal error: the edit would have reordered fields")


def _fm_eol(split: Split) -> str:
    for line in split.fm_lines:
        if line.endswith("\r\n"):
            return "\r\n"
        if line.endswith("\n"):
            return "\n"
    return split.eol


def _line_eol(line: str, default: str) -> str:
    if line.endswith("\r\n"):
        return "\r\n"
    if line.endswith("\n"):
        return "\n"
    return default


def _is_date_text(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) is not None


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return list(value)
    return [value]


def edit_frontmatter(text: str, set_fields: dict[str, str | None] | None = None, add_to_lists: dict[str, str] | None = None, key_order: Sequence[str] = NODE_KEY_ORDER) -> str:
    ed = FrontmatterEditor(text, key_order)
    for k, v in (set_fields or {}).items():
        ed.set(k, v)
    for k, v in (add_to_lists or {}).items():
        ed.add_to_list(k, v)
    return ed.apply()


def date_text(d: dt.date) -> str:
    return d.isoformat()
