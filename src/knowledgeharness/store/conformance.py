"""Test vectors for docs/spec/records.md, and the format-drift check.

`build_vectors` writes the vectors deterministically with the vendored store and the
harness writer. `check_vectors` verifies each committed vector and compares the result
with EXPECTED.json. `regenerate_diff` rebuilds the vectors and lists every file whose
bytes differ from the committed copy.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import GENESIS_HASH, JsonValue, verify_file
from knowledgeharness.records.store import encode_line
from knowledgeharness.store.anchor import anchor_path, verify
from knowledgeharness.store.writer import open_run, run_lock_path

EXPECTED_FILE = "EXPECTED.json"

# name -> (ok, first break (line, kind) or None, valid records before any chain break)
EXPECTED: dict[str, tuple[bool, tuple[int, str] | None, int]] = {
    "clean": (True, None, 4),
    "edited": (False, (2, "seal"), 1),
    "resealed": (False, (3, "chain"), 2),
    "deleted": (False, (3, "chain"), 2),
    "reordered": (False, (2, "chain"), 1),
    "renumbered": (False, (2, "sequence"), 1),
    "crlf": (False, (1, "carriage-return"), 0),
    "bom": (False, (1, "malformed"), 0),
    "nbsp": (False, (2, "seal"), 1),
    "latin1": (False, (2, "encoding"), 1),
    "blank": (False, (3, "blank-line"), 2),
    "torn": (False, (4, "torn-tail"), 3),
    "truncated": (False, (2, "anchor"), 2),
    "rewritten": (False, (4, "anchor"), 4),
}

DATA: list[dict[str, JsonValue]] = [
    {"text": "first"},
    {"text": "café — à la ligne", "n": 2},
    {"list": [1, "two", None, True, {"nested": "x"}], "ratio": 0.1},
    {"text": "last", "big": 12345678901234567890, "small": -2.5e-7},
]


def reencode(line: bytes, **changes: Any) -> bytes:
    """`line` with fields changed and its seal recomputed; LF included."""
    obj = json.loads(line)
    obj.update(changes)
    return encode_line(obj["seq"], obj["ts"], obj["kind"], obj["prev"], obj["data"]) + b"\n"


def rechain(lines: list[bytes]) -> list[bytes]:
    """Renumber, relink and reseal every line: a whole-file rewrite."""
    out: list[bytes] = []
    prev = GENESIS_HASH
    for seq, raw in enumerate(lines):
        line = reencode(raw, seq=seq, prev=prev)
        out.append(line)
        prev = hashlib.sha256(line[:-1]).hexdigest()
    return out


def build_vectors(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    clean = out / "clean.jsonl"
    clock = FixedClock(datetime(2026, 1, 1, tzinfo=UTC))
    with open_run(clean, clock=clock) as writer:
        for data in DATA:
            writer.append(data)
            clock.advance_seconds(1)
    for side in (clean.with_name(clean.name + ".lock"), run_lock_path(clean)):
        side.unlink()
    lines = clean.read_bytes().splitlines(keepends=True)
    head = anchor_path(clean).read_bytes()

    def put(name: str, body: bytes, with_head: bool = False) -> None:
        (out / f"{name}.jsonl").write_bytes(body)
        if with_head:
            anchor_path(out / f"{name}.jsonl").write_bytes(head)

    text = "café — à la ligne".encode()
    put("edited", b"".join([lines[0], lines[1].replace(text, b"edited"), *lines[2:]]))
    second = json.loads(lines[1])
    resealed = reencode(lines[1], data=dict(second["data"], text="edited"))
    put("resealed", b"".join([lines[0], resealed, *lines[2:]]))
    put("deleted", b"".join([lines[0], lines[1], lines[3]]))
    put("reordered", b"".join([lines[0], lines[2], lines[1], lines[3]]))
    put("renumbered", b"".join([lines[0], reencode(lines[1], seq=5), *lines[2:]]))
    put("crlf", b"".join(x.replace(b"\n", b"\r\n") for x in lines))
    put("bom", b"\xef\xbb\xbf" + b"".join(lines))
    nbsp = lines[1].replace("café ".encode(), "café\u00a0".encode())
    put("nbsp", b"".join([lines[0], nbsp, *lines[2:]]))
    latin1 = lines[1].replace("é".encode(), b"\xe9")
    put("latin1", b"".join([lines[0], latin1, *lines[2:]]))
    put("blank", b"".join([lines[0], lines[1], b"\n", *lines[2:]]))
    put("torn", b"".join(lines)[:-9])
    put("truncated", b"".join(lines[:2]), with_head=True)
    # Same byte length as the original, so the anchored size still ends on a line end.
    forged = lines[1].replace("café".encode(), "cafè".encode())
    put("rewritten", b"".join(rechain([lines[0], forged, *lines[2:]])), with_head=True)

    expected = {
        name: {
            "ok": ok,
            "first_break": None if fb is None else {"line": fb[0], "kind": fb[1]},
            "records": n,
        }
        for name, (ok, fb, n) in EXPECTED.items()
    }
    (out / EXPECTED_FILE).write_bytes(
        json.dumps(expected, indent=2, sort_keys=True).encode("utf-8") + b"\n"
    )


@dataclass(frozen=True)
class VectorResult:
    name: str
    expected_ok: bool
    agrees: bool
    detail: str


def check_vectors(
    vectors: Path, *, verify_file: Callable[..., Any] = verify_file
) -> list[VectorResult]:
    """Verify every vector named in EXPECTED.json and compare with it."""
    expected = json.loads((vectors / EXPECTED_FILE).read_bytes())
    results = []
    for name, exp in sorted(expected.items()):
        report = verify(vectors / f"{name}.jsonl", verify_file=verify_file)
        brk = report.brk
        got = None if brk is None else {"line": brk.line, "kind": brk.kind}
        agrees = (report.ok, got, report.records) == (
            exp["ok"],
            exp["first_break"],
            exp["records"],
        )
        detail = f"ok={report.ok} first_break={got} records={report.records}"
        results.append(VectorResult(name, bool(exp["ok"]), agrees, detail))
    return results


def _files(d: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in d.iterdir() if p.is_file()}


def regenerate_diff(vectors: Path, scratch: Path) -> list[str]:
    """Rebuild the vectors in `scratch` and name every file that differs from `vectors`."""
    target = scratch / "vectors"
    if target.exists():
        shutil.rmtree(target)
    build_vectors(target)
    have, want = _files(vectors), _files(target)
    return sorted(n for n in set(have) | set(want) if have.get(n) != want.get(n))
