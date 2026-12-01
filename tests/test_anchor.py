"""Head anchor: truncation at a line boundary and a full rewrite are caught.

The anchor file `<store>.head` holds the count, head hash and byte size of the store
when a run ended. Verification feeds them to the vendored `verify_file` as `limit`,
`expected_count` and `expected_head`, so records appended after the anchor are allowed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from helpers import rechain, report, write_store

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import verify_file
from knowledgeharness.scoring import Rate
from knowledgeharness.store import anchor_path, open_run, read_anchor, verify


def test_truncation_at_a_line_boundary_is_caught(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 5)
    store_path.write_bytes(b"".join(lines[:3]))
    assert verify_file(store_path).ok  # the chain alone cannot see it
    result = verify(store_path)
    assert not result.ok
    assert result.brk is not None
    assert result.brk.kind == "anchor"
    assert result.records == 3


def test_full_rewrite_with_recomputed_hashes_is_caught(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 4)
    edited = list(lines)
    edited[1] = lines[1].replace(b"record 1", b"forged 1")
    forged = rechain(edited)
    store_path.write_bytes(b"".join(forged))
    assert verify_file(store_path).ok  # the chain alone cannot see it
    result = verify(store_path)
    assert not result.ok
    assert result.brk is not None
    assert result.brk.kind == "anchor"


def test_anchor_plants_scored(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 4)
    plants = {
        "drop last line": b"".join(lines[:3]),
        "drop last two lines": b"".join(lines[:2]),
        "drop all lines": b"",
        "rewrite all with a longer record 2": b"".join(
            rechain([lines[0], lines[1].replace(b"record 1", b"record 1 forged"), *lines[2:]])
        ),
    }
    caught = 0
    for tampered in plants.values():
        store_path.write_bytes(tampered)
        brk = verify(store_path).brk
        if brk is not None and brk.kind == "anchor":
            caught += 1
    report("anchor: truncations and rewrites caught", Rate(caught, len(plants)))
    assert caught == len(plants)


def test_records_after_the_anchor_are_accepted(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 3)
    writer = open_run(store_path, clock=clock)
    writer.append({"i": 3})
    writer.release_without_anchor()
    result = verify(store_path)
    assert result.ok, result.describe()
    assert result.records == 4


def test_anchor_is_written_at_close(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 2)
    anchor = read_anchor(anchor_path(store_path))
    assert anchor is not None
    assert anchor.count == 2
    assert anchor.head == hashlib.sha256(lines[-1].rstrip(b"\n")).hexdigest()
    assert anchor.size == len(b"".join(lines))
    raw = anchor_path(store_path).read_bytes()
    assert raw.endswith(b"\n") and b"\r" not in raw
    assert list(json.loads(raw)) == ["count", "head", "size"]


def test_missing_anchor_is_noted_not_failed(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 2, anchor=False)
    result = verify(store_path)
    assert result.ok
    assert result.notes == ["no head anchor"]


def test_unreadable_anchor_is_a_break(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 2)
    anchor_path(store_path).write_bytes(b'{"count":2}\n')
    result = verify(store_path)
    assert result.brk is not None and result.brk.kind == "anchor"
