"""Append to and read the runtime's record stores (`runs.jsonl`, `spend.jsonl`, ...).

Several processes write `runs.jsonl` (the scheduler, each detached worker), so a write opens the
store for one run, appends one record and closes it: the run lock is held only that long. A store
whose tail was torn by a killed writer is repaired first (the fragment is kept in a side file,
not discarded), then the append goes ahead.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.records import ChainBreakError, JsonValue, Record, RecordStore
from knowledgeharness.records.store import KIND_RECORD
from knowledgeharness.store import KH_SYNC_DENY_FRAGMENTS, open_run


def stamp(component: str, data: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
    """Provenance every record carries besides its run_id (data model section 1)."""
    return {**data, "component": component, "harness_version": __version__}


def append_record(
    path: Path, data: Mapping[str, JsonValue], *, clock: Clock, wait: float = 30.0
) -> Record:
    path = Path(path)
    try:
        writer = open_run(path, clock=clock, wait=wait)
    except ChainBreakError as exc:
        if exc.brk.kind != "torn-tail":
            raise
        RecordStore(path, deny_fragments=KH_SYNC_DENY_FRAGMENTS, clock=clock.now).recover()
        writer = open_run(path, clock=clock, wait=wait)
    try:
        return writer.append(data)
    finally:
        writer.close()


def read_rows(path: Path, kind: str | None = None) -> list[tuple[int, dict[str, Any]]]:
    """`(seq, data)` of every ordinary record, oldest first, optionally those of one `kind`.
    Raises ChainBreakError at the first break, so nothing after damage is returned."""
    path = Path(path)
    if not path.exists():
        return []
    out: list[tuple[int, dict[str, Any]]] = []
    for rec in RecordStore(path, deny_fragments=KH_SYNC_DENY_FRAGMENTS).records():
        if rec.kind != KIND_RECORD:
            continue
        if kind is None or rec.data.get("kind") == kind:
            out.append((rec.seq, dict(rec.data)))
    return out


def read_data(path: Path, kind: str | None = None) -> list[dict[str, Any]]:
    """The `data` of every ordinary record, oldest first, optionally those of one `kind`."""
    return [data for _seq, data in read_rows(path, kind)]
