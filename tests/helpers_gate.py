"""Recording stubs and builders for the Write Gate and Unified Reader tests.

Nothing here reaches an account. A stub's `calls` list is what a real connector would
have been asked to do; the tests assert on it.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import Caller, GateProfile, WriteGate, manifest_digest
from knowledgeharness.stubs import RecordingStub

CAL_OPS = (
    "create_event",
    "delete_event",
    "get_event",
    "list_calendars",
    "list_changes",
    "list_events",
    "token_scopes",
    "update_event",
)
REF_OPS = (
    "add_to_collection",
    "attach_linked_file",
    "create_item",
    "get_item",
    "list_items",
    "token_scopes",
    "trash_item",
)
GRANT = "grant:g1"
ATTENDED = Caller(actor="test", attended=True)

CAL_WRITES = ("create_event", "update_event", "delete_event")
REF_WRITES = ("create_item", "attach_linked_file", "add_to_collection", "trash_item")


def make_calendar(
    events: dict[tuple[str, str], dict[str, Any]] | None = None,
    *,
    scopes: tuple[str, ...] = ("calendar.events",),
    ops: tuple[str, ...] = CAL_OPS,
    readback_changes_summary: bool = False,
) -> tuple[RecordingStub, dict[tuple[str, str], dict[str, Any]]]:
    store: dict[tuple[str, str], dict[str, Any]] = dict(events or {})

    def create_event(calendar_id: str, event: dict[str, Any]) -> dict[str, Any]:
        eid = f"evt-{len(store) + 1}"
        kept = dict(event)
        if readback_changes_summary:
            kept["summary"] = "something else"
        store[(calendar_id, eid)] = {"id": eid, **kept, "organizer": {"self": True}}
        return {"id": eid}

    def update_event(calendar_id: str, event_id: str, event: dict[str, Any]) -> dict[str, Any]:
        store[(calendar_id, event_id)].update(event)
        return {"id": event_id}

    def delete_event(calendar_id: str, event_id: str) -> dict[str, Any]:
        store.pop((calendar_id, event_id), None)
        return {"id": event_id}

    def get_event(calendar_id: str, event_id: str) -> dict[str, Any] | None:
        return store.get((calendar_id, event_id))

    stub = RecordingStub(
        "calendar",
        responses={
            "create_event": create_event,
            "update_event": update_event,
            "delete_event": delete_event,
            "get_event": get_event,
            "token_scopes": lambda: list(scopes),
            "list_operations": lambda: list(ops),
        },
    )
    return stub, store


def make_reference_manager(
    *, scopes: tuple[str, ...] = ("library.read", "library.write"), ops: tuple[str, ...] = REF_OPS
) -> tuple[RecordingStub, dict[str, dict[str, Any]]]:
    items: dict[str, dict[str, Any]] = {}

    def create_item(item: dict[str, Any]) -> dict[str, Any]:
        key = f"ITEM{len(items) + 1}"
        items[key] = {"key": key, **item, "linked_files": [], "collections": [], "deleted": False}
        return {"key": key, "id": key}

    def attach_linked_file(key: str, path: str) -> dict[str, Any]:
        items[key]["linked_files"].append(path)
        return {"key": key, "id": key}

    def add_to_collection(key: str, collection: str) -> dict[str, Any]:
        items[key]["collections"].append(collection)
        return {"key": key, "id": key}

    def trash_item(key: str) -> dict[str, Any]:
        items[key]["deleted"] = True
        return {"key": key, "id": key}

    stub = RecordingStub(
        "reference-manager",
        responses={
            "create_item": create_item,
            "attach_linked_file": attach_linked_file,
            "add_to_collection": add_to_collection,
            "trash_item": trash_item,
            "get_item": lambda key: items.get(key),
            "list_items": lambda: list(items.values()),
            "token_scopes": lambda: list(scopes),
            "list_operations": lambda: list(ops),
        },
    )
    return stub, items


def make_profile(tmp_path: Path, **overrides: Any) -> GateProfile:
    fields: dict[str, Any] = {
        "vault": tmp_path / "vault",
        "sources_tree": tmp_path / "sources",
        "grants": frozenset({GRANT}),
        "max_scopes": {
            "cal": frozenset({"calendar.events"}),
            "ref": frozenset({"library.read", "library.write"}),
        },
        "manifest_pins": {
            "cal": manifest_digest(CAL_OPS),
            "ref": manifest_digest(REF_OPS),
        },
    }
    fields.update(overrides)
    (tmp_path / "vault").mkdir(parents=True, exist_ok=True)
    (tmp_path / "sources").mkdir(exist_ok=True)
    return GateProfile(**fields)


def start_gate(
    tmp_path: Path,
    clock: FixedClock,
    *,
    cal: RecordingStub | None = None,
    ref: RecordingStub | None = None,
    profile: GateProfile | None = None,
    run_id: str = "run-TEST",
) -> tuple[WriteGate, RecordingStub, RecordingStub]:
    cal_stub = cal if cal is not None else make_calendar()[0]
    ref_stub = ref if ref is not None else make_reference_manager()[0]
    gate = WriteGate.start(
        profile or make_profile(tmp_path),
        tmp_path / "data",
        {"cal": cal_stub, "ref": ref_stub},
        clock=clock,
        run_id=run_id,
    )
    return gate, cal_stub, ref_stub


def attempts(data_root: Path) -> list[dict[str, Any]]:
    """Every record's data in writes.jsonl, read from the bytes on disk."""
    return _lines(data_root / "writes.jsonl")


def owned(data_root: Path) -> list[dict[str, Any]]:
    return _lines(data_root / "owned_events.jsonl")


def _lines(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out: list[dict[str, Any]] = []
    for line in path.read_bytes().splitlines():
        out.append(json.loads(line)["data"])
    return out


def refusals(data_root: Path) -> list[dict[str, Any]]:
    return [a for a in attempts(data_root) if a.get("decision") == "REFUSED"]


def writes_made(stub: RecordingStub, writes: tuple[str, ...]) -> int:
    return sum(stub.count(op) for op in writes)


def event(summary: str = "Reading group", **extra: Any) -> dict[str, Any]:
    return {
        "summary": summary,
        "start": {"dateTime": "2026-11-18T10:00:00+00:00"},
        "end": {"dateTime": "2026-11-18T11:00:00+00:00"},
        **extra,
    }


Fn = Callable[..., Any]


STARTUP_READS = {"token_scopes", "list_operations"}


def only_startup_reads(stub: RecordingStub) -> bool:
    """True when the only calls the stub saw are the two reads made at start."""
    return {c.op for c in stub.calls} <= STARTUP_READS
