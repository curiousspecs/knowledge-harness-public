"""Citation-check records in the per-piece ledger (data model sections 2 and 6)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.records import JsonValue
from knowledgeharness.runtime.stores import append_record, stamp


def write_checks(
    path: Path, records: Sequence[dict[str, Any]], *, run_id: str, clock: Clock
) -> None:
    """Append each `citation_check` record. Records are never edited; a later check of the
    same citation is a new record."""
    for rec in records:
        data: dict[str, JsonValue] = stamp("CL", {**rec, "run_id": run_id})
        append_record(Path(path), data, clock=clock)
