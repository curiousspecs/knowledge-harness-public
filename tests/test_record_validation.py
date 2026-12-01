"""What the store accepts as a record, and the envelope it writes (lab-harness ADR 0001)."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

import pytest

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import GENESIS_HASH, RecordDataError, RecordStore
from knowledgeharness.store import anchor_path, open_run


def test_envelope_fields(store_path: Path, clock: FixedClock) -> None:
    w = open_run(store_path, clock=clock)
    w.append({"b": 1, "a": "é"})
    w.append({"list": [1, "two", None, True]})
    w.close()
    lines = store_path.read_bytes().splitlines()
    first, second = (json.loads(x) for x in lines)
    assert list(first) == ["seq", "ts", "kind", "prev", "data", "sha"]
    assert first["seq"] == 0 and second["seq"] == 1
    assert first["kind"] == "record"
    assert first["prev"] == GENESIS_HASH
    assert second["prev"] == hashlib.sha256(lines[0]).hexdigest()
    assert first["ts"] == "2026-11-15T12:00:00.000000Z"
    # The caller's payload, as given, in the caller's key order; the store adds nothing.
    assert list(first["data"]) == ["b", "a"]
    assert first["data"] == {"b": 1, "a": "é"}
    # The seal is the SHA-256 of the line up to ,"sha": with the closing brace restored.
    cut = lines[0].index(b',"sha":"')
    assert first["sha"] == hashlib.sha256(lines[0][:cut] + b"}").hexdigest()
    assert '"a":"é"'.encode() in lines[0]  # no ASCII escaping


@pytest.mark.parametrize(
    "data",
    [
        {"x": float("nan")},
        {"x": math.inf},
        {"x": {"y": [-math.inf]}},
        {"x": b"bytes"},
        {"x": "\ud800"},
        {"x": object()},
        {1: "a", "1": "b"},
    ],
    ids=["nan", "inf", "nested-inf", "bytes", "lone-surrogate", "object", "colliding-keys"],
)
def test_invalid_data_refused(store_path: Path, clock: FixedClock, data: Any) -> None:
    w = open_run(store_path, clock=clock)
    with pytest.raises(RecordDataError):
        w.append(data)
    w.append({"still": "writable"})  # a refused payload does not stop the writer
    w.close()
    assert len(store_path.read_bytes().splitlines()) == 1


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        ({"x": 1.5}, {"x": 1.5}),
        ({"x": {"y": [0.1, -2.5e-7]}}, {"x": {"y": [0.1, -2.5e-7]}}),
        ({"x": (1, 2)}, {"x": [1, 2]}),
        ({1: "non-string key"}, {"1": "non-string key"}),
    ],
    ids=["float", "nested-floats", "tuple", "int-key"],
)
def test_values_stored_after_a_json_round_trip(
    store_path: Path, clock: FixedClock, given: Any, stored: Any
) -> None:
    with open_run(store_path, clock=clock) as w:
        w.append(given)
    assert next(RecordStore(store_path).records()).data == stored


def test_closed_writer_refuses(store_path: Path, clock: FixedClock) -> None:
    w = open_run(store_path, clock=clock)
    w.close()
    with pytest.raises(RuntimeError):
        w.append({})


def test_context_manager_writes_anchor(store_path: Path, clock: FixedClock) -> None:
    with open_run(store_path, clock=clock) as w:
        w.append({})
    assert anchor_path(store_path).exists()
