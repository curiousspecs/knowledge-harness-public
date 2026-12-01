"""Ingestion's records (`ingest.jsonl` in the data root): the claim on a deposit, one record
per item, and one receipt per shelved file. The store is the harness's own record store: hash
chained, one writer at a time, verified like every other."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.records import JsonValue, RecordStore
from knowledgeharness.records.store import KIND_RECORD
from knowledgeharness.runtime.stores import append_record, read_data, stamp

STORE = "ingest.jsonl"
COMPONENT = "IN"


def store_path(data_root: Path) -> Path:
    return Path(data_root) / STORE


def append(data_root: Path, data: dict[str, Any], *, clock: Clock, run_id: str) -> None:
    body: dict[str, JsonValue] = json.loads(json.dumps({**data, "run_id": run_id}, default=str))
    append_record(store_path(data_root), stamp(COMPONENT, body), clock=clock)


def rows(data_root: Path, kind: str | None = None) -> list[dict[str, Any]]:
    return read_data(store_path(data_root), kind)


def timed_rows(data_root: Path, kind: str) -> list[tuple[datetime, dict[str, Any]]]:
    """`(recorded at, data)` of every record of one kind, oldest first."""
    path = store_path(data_root)
    if not path.exists():
        return []
    out = []
    for rec in RecordStore(path).records():
        if rec.kind == KIND_RECORD and rec.data.get("kind") == kind:
            out.append((datetime.fromisoformat(rec.ts), dict(rec.data)))
    return out
