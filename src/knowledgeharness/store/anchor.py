"""The head anchor: the harness's answer to the gap lab-harness ADR 0001 names.

The chain cannot see records cut from the end of a file at a line boundary, nor a
file rewritten with every hash recomputed. ADR 0001 leaves that to "an anchor outside
the file" and gives `verify_file` the `expected_count` and `expected_head` arguments
for it; lab-harness keeps no anchor file itself.

`<store>.head` is one line, `{"count":n,"head":h,"size":s}` and an LF: the number of
records, the line hash of the last of them (64 zeros for none) and the store's size in
bytes when a run ended. Verification walks the whole file, then walks its first `size`
bytes again with `expected_count=n` and `expected_head=h`. Records appended after the
anchor are therefore allowed; anything that changes the anchored part is a break of
kind `anchor`. An anchor rewritten together with the file is not caught.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from knowledgeharness.records import GENESIS_HASH, Break, VerifyReport, verify_file
from knowledgeharness.records.store import KIND_ANCHOR

_O_BINARY = getattr(os, "O_BINARY", 0)
_FIELDS = ("count", "head", "size")
_HEX = frozenset("0123456789abcdef")


def anchor_path(path: Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ".head")


@dataclass(frozen=True)
class Anchor:
    count: int
    head: str
    size: int

    def encode(self) -> bytes:
        body = {"count": self.count, "head": self.head, "size": self.size}
        return json.dumps(body, separators=(",", ":")).encode("ascii") + b"\n"


def read_anchor(apath: Path) -> Anchor | None:
    """The anchor in `apath`, None if there is no file; ValueError if it cannot be read."""
    try:
        raw = apath.read_bytes()
    except FileNotFoundError:
        return None
    try:
        obj: Any = json.loads(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"{apath}: not an anchor: {exc}") from exc
    if not isinstance(obj, dict) or tuple(obj) != _FIELDS:
        raise ValueError(f"{apath}: not an anchor object with fields {_FIELDS}")
    count, head, size = obj["count"], obj["head"], obj["size"]
    ok_ints = all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (count, size))
    if not ok_ints or not isinstance(head, str) or len(head) != 64 or not _HEX.issuperset(head):
        raise ValueError(f"{apath}: anchor fields have the wrong type")
    anchor = Anchor(count, head, size)
    if anchor.encode() != raw:
        raise ValueError(f"{apath}: anchor is not in its canonical form")
    return anchor


def write_anchor(apath: Path, anchor: Anchor) -> None:
    """Replace the anchor whole: write a temporary file, sync it, rename it over the old."""
    tmp = apath.with_name(apath.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | _O_BINARY, 0o644)
    try:
        data = anchor.encode()
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view) :]
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, apath)


VerifyFile = Callable[..., Any]


@dataclass(frozen=True)
class AnchoredReport:
    """The vendored report for the whole file, plus the anchor's verdict.

    `brk` is the first break: the chain's own, or else one of kind `anchor`.
    `records` and `head` are the vendored walk's (valid records before any chain break).
    """

    path: Path
    whole: VerifyReport
    brk: Break | None
    anchor: Anchor | None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.brk is None

    @property
    def records(self) -> int:
        return int(self.whole.records)

    @property
    def head(self) -> str:
        return str(self.whole.head)

    def describe(self) -> str:
        w = self.whole
        endings = f"LF={w.lf} CRLF={w.crlf} CR={w.bare_cr}"
        if self.anchor is None:
            anchored = "no anchor"
        else:
            anchored = f"anchor {self.anchor.count} record(s) at {self.anchor.size} bytes"
        if self.brk is None:
            out = [f"OK {self.path}: {w.records} record(s), head {w.head}, {anchored}, {endings}"]
        else:
            out = [
                f"BROKEN {self.path}: {self.brk} "
                f"({w.records} valid record(s) before it, {anchored}, {endings})"
            ]
        out += [f"  note: {n}" for n in self.notes]
        return "\n".join(out)


def _empty(path: Path) -> VerifyReport:
    return VerifyReport(path, 0, GENESIS_HASH, None, 0, 0, 0)


def _anchor_break(path: Path, anchor: Anchor, verify_file: VerifyFile) -> Break | None:
    """Check the anchored part of the file with the vendored count and head check."""
    if not path.exists():
        if anchor.count == 0:
            return None
        return Break(1, KIND_ANCHOR, f"store missing; the anchor counts {anchor.count}")
    part = verify_file(
        path, limit=anchor.size, expected_count=anchor.count, expected_head=anchor.head
    )
    if part.brk is None:
        return None
    detail = str(part.brk.detail)
    if part.brk.kind != KIND_ANCHOR:
        detail = f"the anchored first {anchor.size} bytes end in {part.brk.kind}: {detail}"
    return Break(int(part.brk.line), KIND_ANCHOR, f"{detail} (anchor {anchor_path(path).name})")


def verify(path: Path, *, verify_file: VerifyFile = verify_file) -> AnchoredReport:
    """Verify a store and its head anchor. Takes no lock and changes nothing.

    `verify_file` is the vendored function; the cross-check passes lab-harness's own.
    """
    path = Path(path)
    whole = verify_file(path) if path.exists() else _empty(path)
    brk: Break | None = None
    if whole.brk is not None:
        brk = Break(int(whole.brk.line), str(whole.brk.kind), str(whole.brk.detail))
    notes: list[str] = []
    anchor: Anchor | None = None
    try:
        anchor = read_anchor(anchor_path(path))
    except ValueError as exc:
        if brk is None:
            brk = Break(1, KIND_ANCHOR, f"anchor cannot be read: {exc}")
    else:
        if anchor is None:
            if whole.records:
                notes.append("no head anchor")
        elif brk is None:
            brk = _anchor_break(path, anchor, verify_file)
    return AnchoredReport(path=path, whole=whole, brk=brk, anchor=anchor, notes=notes)
