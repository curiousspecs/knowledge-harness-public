"""Reconciliation: a read-only comparison of the write log with what the account shows.

It reports any change in the account that has no matching write attempt, and any attempt
whose plan was issued and never confirmed. It reads the account and writes nothing to it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from knowledgeharness.records import RecordStore
from knowledgeharness.store import verify

_CHANGE_OF = {
    "cal.create_event": "created",
    "cal.update_event": "updated",
    "cal.delete_own_event": "deleted",
}


@dataclass(frozen=True)
class ObservedChange:
    source: str
    calendar_id: str
    event_id: str
    change: str  # created, updated, deleted


@dataclass(frozen=True)
class Unconfirmed:
    wa_id: str
    op: str


@dataclass
class ReconcileReport:
    unmatched: list[ObservedChange] = field(default_factory=list)
    unconfirmed: list[Unconfirmed] = field(default_factory=list)
    chain_ok: bool = True


def fetch_changes(connector: Any, source: str, *, since: datetime) -> list[ObservedChange]:
    """Ask the account what changed since `since`. A read; the connector's `list_changes`."""
    rows = connector.list_changes(since=since.isoformat())
    return [
        ObservedChange(source, str(r["calendar_id"]), str(r["event_id"]), str(r["change"]))
        for r in rows or []
    ]


def unmatched_changes(
    observed: list[ObservedChange], covered: set[tuple[str, str, str]]
) -> list[ObservedChange]:
    return [o for o in observed if (o.calendar_id, o.event_id, o.change) not in covered]


def reconcile(data_root: Path, observed: list[ObservedChange]) -> ReconcileReport:
    path = Path(data_root) / "writes.jsonl"
    if not path.exists():
        return ReconcileReport(unmatched=list(observed))
    if verify(path).brk is not None:
        return ReconcileReport(unmatched=list(observed), chain_ok=False)
    attempts: dict[str, dict[str, Any]] = {}
    results: dict[str, dict[str, Any]] = {}
    for rec in RecordStore(path).records():
        data = rec.data
        if data.get("kind") == "write_attempt" and data.get("decision") == "ALLOWED":
            attempts[str(data["wa_id"])] = data
        elif data.get("kind") == "write_result":
            results[str(data["supersedes"])] = data
    covered: set[tuple[str, str, str]] = set()
    report = ReconcileReport()
    for wa_id, attempt in attempts.items():
        op = str(attempt["requested_operation"])
        result = results.get(wa_id)
        if result is None:
            report.unconfirmed.append(Unconfirmed(wa_id, op))
        change = _CHANGE_OF.get(op)
        if change is None:
            continue
        target = attempt.get("target") or {}
        event_id = (
            (result or {}).get("provider_ref")
            if op == "cal.create_event"
            else target.get("event_id")
        )
        if event_id:
            covered.add((str(target.get("calendar_id")), str(event_id), change))
    report.unmatched = unmatched_changes(observed, covered)
    return report
