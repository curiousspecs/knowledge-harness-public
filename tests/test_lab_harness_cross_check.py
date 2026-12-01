"""Cross-check with lab-harness's own, unmodified record store.

A store written by `labharness.records` (imported from a lab-harness checkout, read
only, no bytecode written there) verifies with `knowledgeharness.records`, and a store
written here verifies there; the same records give the same bytes; and the spec vectors
give the same first break under both.

Skipped when no lab-harness checkout is found. The default place is a
`lab-harness` folder beside this repository; KH_LAB_HARNESS overrides it.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from knowledgeharness import records as kh
from knowledgeharness.clock import FixedClock
from knowledgeharness.store import anchor_path, open_run, read_anchor
from knowledgeharness.store import verify as kh_verify

_SIBLING = Path(__file__).resolve().parents[2] / "lab-harness"
LAB = Path(os.environ.get("KH_LAB_HARNESS", str(_SIBLING)))
LAB_SRC = LAB / "src"
VECTORS = Path(__file__).resolve().parents[1] / "docs" / "spec" / "vectors"

pytestmark = pytest.mark.skipif(
    not (LAB_SRC / "labharness" / "records" / "store.py").is_file(),
    reason=f"lab-harness checkout not found at {LAB} (set KH_LAB_HARNESS); cross-check not run",
)

PAYLOADS: list[dict[str, Any]] = [
    {"text": "first"},
    {"text": "café — à la ligne", "n": 2, "ratio": 0.25},
    {"nested": {"z": 1, "a": [1, "two", None, True, -3.5e-7]}, "big": 12345678901234567890},
    {"emoji": "\U0001f9ea", "tab": "a\tb", "quote": 'say "x"\\', "empty": {}},
]


@pytest.fixture(scope="module")
def lab() -> Iterator[ModuleType]:
    """`labharness.records` from the checkout, imported without writing to it."""
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(LAB_SRC))
    try:
        import labharness.records as module

        assert Path(module.__file__ or "").is_relative_to(LAB_SRC)
        yield module
    finally:
        sys.path.remove(str(LAB_SRC))
        sys.dont_write_bytecode = before


def _clock(start: datetime) -> Any:
    state = {"now": start}

    def now() -> datetime:
        value = state["now"]
        state["now"] = value + timedelta(seconds=1)
        return value

    return now


START = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)


def test_lab_written_store_verifies_here(lab: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "lab.jsonl"
    store = lab.RecordStore(path, clock=_clock(START))
    for data in PAYLOADS:
        store.append(data)
    theirs = store.verify()
    ours = kh.verify_file(path)
    assert theirs.ok and ours.ok
    assert (ours.records, ours.head) == (theirs.records, theirs.head) == (4, theirs.head)
    assert [r.data for r in kh.RecordStore(path).records()] == PAYLOADS
    # The harness then appends to the same file, and lab-harness still verifies it.
    kh.RecordStore(path, clock=_clock(START + timedelta(hours=1))).append({"by": "kh"})
    assert lab.verify_file(path).ok
    assert lab.verify_file(path).records == 5


def test_kh_written_store_verifies_in_lab_harness(lab: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "kh.jsonl"
    clock = FixedClock(START)
    writer = open_run(path, clock=clock)
    for data in PAYLOADS:
        writer.append(data)
        clock.advance_seconds(1)
    writer.close()
    theirs = lab.verify_file(path)
    assert theirs.ok and theirs.records == 4
    assert [r.data for r in lab.RecordStore(path).records()] == PAYLOADS
    anchor = read_anchor(anchor_path(path))
    assert anchor is not None
    # lab-harness's own anchor check, fed from the harness's anchor file, agrees.
    assert lab.verify_file(
        path, limit=anchor.size, expected_count=anchor.count, expected_head=anchor.head
    ).ok
    lab.RecordStore(path, clock=_clock(START + timedelta(hours=1))).append({"by": "lab"})
    assert kh_verify(path).ok


def test_same_records_give_the_same_bytes(lab: ModuleType, tmp_path: Path) -> None:
    a, b = tmp_path / "lab.jsonl", tmp_path / "kh.jsonl"
    theirs = lab.RecordStore(a, clock=_clock(START))
    ours = kh.RecordStore(b, clock=_clock(START))
    for data in PAYLOADS:
        theirs.append(data)
        ours.append(data)
    assert a.read_bytes() == b.read_bytes()


def test_spec_vectors_give_the_same_answer_in_lab_harness(lab: ModuleType) -> None:
    expected = json.loads((VECTORS / "EXPECTED.json").read_bytes())
    differ = []
    for name, exp in sorted(expected.items()):
        path = VECTORS / f"{name}.jsonl"
        result = kh_verify(path, verify_file=lab.verify_file)
        got = None if result.brk is None else {"line": result.brk.line, "kind": result.brk.kind}
        if (result.ok, got, result.records) != (exp["ok"], exp["first_break"], exp["records"]):
            differ.append(f"{name}: {result.ok} {got} {result.records} vs {exp}")
    assert differ == []
