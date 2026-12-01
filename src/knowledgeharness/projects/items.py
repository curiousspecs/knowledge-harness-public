"""Project item files (PF): front matter, then free prose, one item per file.

The front matter is a small plain subset of YAML so that a person can read and edit it with no
tool: `key: value` lines; a value may be empty, plain, "double-quoted" or 'single-quoted'; a key
with no value may be followed by a list of `  - scalar` lines or of `  - key: value` entries whose
further keys are indented four spaces. Anything else is refused with its line number.

An `Item` keeps every line of the file with its own line ending, so that serialising a parsed item
gives back the bytes it was read from (KH-27). An edit changes only the lines it names.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_BOM = "﻿"
_LINE = re.compile(r"[^\n]*\n|[^\n]+")  # split on LF only, so no other separator splits a line
_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):(?: (.*))?$")
_SAFE_PLAIN = re.compile(r"^[A-Za-z0-9_./@+()-][A-Za-z0-9_./@+() -]*$")

Fields = dict[str, Any]


class ItemError(ValueError):
    """The file is not an item this module can read."""

    def __init__(self, line: int, reason: str) -> None:
        super().__init__(f"line {line}: {reason}")
        self.line = line
        self.reason = reason


@dataclass(frozen=True)
class Problem:
    """A file that could not be used: reported with its file and line, never skipped silently."""

    path: str
    line: int
    reason: str

    def __str__(self) -> str:
        return (
            f"{self.path}:{self.line} {self.reason}" if self.line else f"{self.path} {self.reason}"
        )


def _content(line: str) -> str:
    return line.rstrip("\r\n")


def _scalar(text: str, line_no: int) -> str | None:
    text = text.strip()
    if not text:
        return None
    if text[0] == '"':
        try:
            value = json.loads(text)
        except ValueError as exc:
            raise ItemError(line_no, f"bad double-quoted value: {text}") from exc
        if not isinstance(value, str):
            raise ItemError(line_no, f"bad double-quoted value: {text}")
        return value
    if text[0] == "'":
        if len(text) < 2 or text[-1] != "'":
            raise ItemError(line_no, f"unclosed single quote: {text}")
        return text[1:-1].replace("''", "'")
    return text


def _render(value: str | None) -> str:
    if value is None or value == "":
        return ""
    if _SAFE_PLAIN.match(value) and not value.endswith(" "):
        return value
    return json.dumps(value, ensure_ascii=False)


def _parse_front_matter(lines: list[str], first: int) -> Fields:
    """Parse `lines` (front matter body); `first` is the file line number of lines[0]."""
    fields: Fields = {}
    i = 0
    while i < len(lines):
        no = first + i
        raw = _content(lines[i])
        if not raw.strip():
            i += 1
            continue
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise ItemError(no, "tab in front matter; indent with spaces")
        m = _KEY.match(raw)
        if m is None:
            raise ItemError(no, f"not a 'key: value' line: {raw.strip()[:40]!r}")
        key, rest = m.group(1), m.group(2)
        if key in fields:
            raise ItemError(no, f"key {key!r} appears twice")
        value = _scalar(rest, no) if rest is not None else None
        i += 1
        if value is None and not (rest or "").strip():
            entries, i = _parse_list(lines, i, first)
            if entries is not None:
                fields[key] = entries
                continue
        fields[key] = value
    return fields


def _parse_list(lines: list[str], i: int, first: int) -> tuple[list[Any] | None, int]:
    entries: list[Any] = []
    while i < len(lines):
        no = first + i
        raw = _content(lines[i])
        if not raw.strip():
            break
        if "\t" in raw[: len(raw) - len(raw.lstrip(" \t"))]:
            raise ItemError(no, "tab in front matter; indent with spaces")
        if raw.startswith("  - "):
            body = raw[4:]
            m = _KEY.match(body)
            if m is not None:
                entry: Fields = {m.group(1): _scalar(m.group(2) or "", no)}
                entries.append(entry)
            else:
                entries.append(_scalar(body, no))
            i += 1
        elif raw.startswith("    ") and entries and isinstance(entries[-1], dict):
            m = _KEY.match(raw[4:])
            if m is None:
                raise ItemError(no, f"not a 'key: value' line: {raw.strip()[:40]!r}")
            if m.group(1) in entries[-1]:
                raise ItemError(no, f"key {m.group(1)!r} appears twice in one list entry")
            entries[-1][m.group(1)] = _scalar(m.group(2) or "", no)
            i += 1
        elif raw.startswith(" "):
            raise ItemError(no, f"cannot read this indented line: {raw.strip()[:40]!r}")
        else:
            break
    return (entries or None), i


class Item:
    """One parsed item file. `to_bytes()` rebuilds the file from its lines."""

    def __init__(self, rel: str, data: bytes) -> None:
        self.rel = rel
        self.original = data
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ItemError(0, f"not UTF-8 ({exc.reason})") from exc
        self.bom = text.startswith(_BOM)
        if self.bom:
            text = text[1:]
        self.lines: list[str] = _LINE.findall(text)
        self._load()

    def _load(self) -> None:
        if not self.lines or _content(self.lines[0]) != "---":
            raise ItemError(1, "no front matter (the file must start with ---)")
        end = next((n for n in range(1, len(self.lines)) if _content(self.lines[n]) == "---"), None)
        if end is None:
            raise ItemError(len(self.lines), "front matter is not closed (no closing ---)")
        self._end = end
        self.fields: Fields = _parse_front_matter(self.lines[1:end], 2)

    @property
    def body(self) -> str:
        return "".join(self.lines[self._end + 1 :])

    @property
    def kind(self) -> str:
        return str(self.fields.get("kind") or "")

    @property
    def id(self) -> str:
        return str(self.fields.get("id") or "")

    def to_bytes(self) -> bytes:
        return ((_BOM if self.bom else "") + "".join(self.lines)).encode("utf-8")

    @property
    def changed(self) -> bool:
        return self.to_bytes() != self.original

    def _eol(self) -> str:
        first = self.lines[0]
        return "\r\n" if first.endswith("\r\n") else "\n"

    def set_field(self, key: str, value: str | None) -> None:
        """Set a scalar front-matter field. Only that line changes (or one line is added before
        the closing marker); the file's line ending is kept."""
        if not _KEY.match(f"{key}:"):
            raise ItemError(0, f"bad key {key!r}")
        if isinstance(self.fields.get(key), list):
            raise ItemError(0, f"{key!r} is a list; edit the file by hand")
        text = _render(value)
        rendered = f"{key}: {text}" if text else f"{key}:"
        for n in range(1, self._end):
            line = self.lines[n]
            if _KEY.match(_content(line)) and _content(line).split(":", 1)[0] == key:
                eol = line[len(_content(line)) :] or self._eol()
                self.lines[n] = rendered + eol
                break
        else:
            self.lines.insert(self._end, rendered + self._eol())
        self._load()


def parse_item(data: bytes, rel: str) -> Item:
    return Item(rel, data)


# -- bytes on disk -----------------------------------------------------------------------------


def write_atomic(path: Path, data: bytes) -> None:
    """Write beside the file, then replace it: a crash leaves the old file or the new one."""
    path = Path(path)
    tmp = path.with_name(f".{path.name}.kh-tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def snapshot(root: Path) -> dict[str, str]:
    """POSIX relative path -> sha256 of every file under `root`."""
    root = Path(root)
    out: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            out[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


def _changed_paths(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Paths whose bytes differ between two snapshots, added or removed files included."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def verify_unchanged(before: dict[str, str], root: Path) -> list[str]:
    return _changed_paths(before, snapshot(root))


def roundtrip_check(root: Path, write: Callable[[Path, bytes], None] = write_atomic) -> list[str]:
    """The no-op run of KH-27: load every item, write each one back from its parsed lines, and
    report every file whose bytes are not what they were. Empty means byte-identical."""
    from knowledgeharness.projects.project import load_project

    root = Path(root)
    before = snapshot(root)
    project = load_project(root)
    for item in [project.record, *project.items]:
        write(root / item.rel, item.to_bytes())
    return verify_unchanged(before, root)
