"""T-KH-38: an edited, deleted, reordered or renumbered past line breaks the chain at the
right line, with the right reason."""

from __future__ import annotations

import json
from pathlib import Path

from helpers import reencode, report, write_store

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import RecordStore
from knowledgeharness.scoring import Rate
from knowledgeharness.store import open_run, verify


def _edit_line(line: bytes) -> bytes:
    """Change the payload and leave the seal as it was."""
    return line.replace(b'"text":"record', b'"text":"edited')


def _plants(lines: list[bytes]) -> dict[str, tuple[list[bytes], int, str]]:
    """Each plant: tampered lines, the 1-based line where the break must be reported, the kind.

    In the vendored store `prev` is checked before `seq`, so a deleted or reordered line
    is first seen as a chain break; a renumbered and resealed line as a sequence break.
    """
    edited = list(lines)
    edited[2] = _edit_line(lines[2])
    deleted = lines[:3] + lines[4:]
    reordered = list(lines)
    reordered[3], reordered[4] = lines[4], lines[3]
    renumbered = list(lines)
    renumbered[2] = reencode(lines[2], seq=7)
    return {
        "edit line 3": (edited, 3, "seal"),
        "delete line 4": (deleted, 4, "chain"),
        "reorder 4,5": (reordered, 4, "chain"),
        "renumber line 3 and reseal": (renumbered, 3, "sequence"),
    }


def test_tamperings_found_at_the_right_line(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 6, anchor=False)
    caught = 0
    plants = _plants(lines)
    for name, (tampered, expected_line, expected_kind) in plants.items():
        store_path.write_bytes(b"".join(tampered))
        found = verify(store_path).brk
        if found is not None and (found.line, found.kind) == (expected_line, expected_kind):
            caught += 1
        else:
            print(f"missed: {name}: expected line {expected_line}, got {found}")
    rate = Rate(caught, len(plants))
    report("T-KH-38 tamperings caught at the right line", rate)
    assert caught == len(plants)


def test_resealed_edit_is_reported_at_the_next_line(store_path: Path, clock: FixedClock) -> None:
    lines = write_store(store_path, clock, 5, anchor=False)
    obj = json.loads(lines[1])
    lines[1] = reencode(lines[1], data=dict(obj["data"], text="edited and resealed"))
    store_path.write_bytes(b"".join(lines))
    found = verify(store_path).brk
    assert found is not None
    assert (found.line, found.kind) == (3, "chain")


def test_untouched_log_verifies(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 6)
    result = verify(store_path)
    assert result.ok, result.describe()
    assert result.records == 6
    report("T-KH-38 clean log flagged", Rate(0 if result.ok else 1, 1))


def test_appended_line_verifies(store_path: Path, clock: FixedClock) -> None:
    write_store(store_path, clock, 3)
    writer = open_run(store_path, clock=clock)
    writer.append({"i": 99})
    writer.close()
    result = verify(store_path)
    assert result.ok, result.describe()
    assert [r.seq for r in RecordStore(store_path).records()] == [0, 1, 2, 3]
