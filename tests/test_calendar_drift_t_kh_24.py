"""T-KH-24 / KH-24: drift between tasks and calendar events, and conflicts between events.

The check always reads the calendar it compares against, in the run, through the Unified
Reader. With the calendar unreadable it says "not checked" and reports nothing, because an
unread calendar must never look clean.
"""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from helpers import report
from helpers_todos import (
    NOON,
    TODAY,
    WINDOW,
    calendar_events,
    fixture_inputs,
    make_store,
    open_reader,
    write_calendar,
)
from todo_truth import clean, plant

from knowledgeharness.reader.adapters import FileExportAdapter
from knowledgeharness.reader.items import AdapterRead, Canary, RawItem, Window
from knowledgeharness.scoring import Rate
from knowledgeharness.todos.drift import DriftReport, check_drift

SOURCE = "gcal:fixture"
CANARY = Canary("evt-b03")  # the department meeting: the known-positive probe


class CountingAdapter:
    """Wraps an adapter and counts how many times the calendar was read."""

    item_kind = "event"
    route = "file-export"
    adapter = "counting"
    adapter_version = "0"

    def __init__(self, inner: FileExportAdapter) -> None:
        self.inner, self.source, self.reads = inner, inner.source, 0

    def read(self, window: Window) -> AdapterRead:
        self.reads += 1
        return self.inner.read(window)


def drift(
    tmp_path: Path, adapter: Any = None, *, canary: Canary | None = CANARY, **kw: Any
) -> DriftReport:
    store = make_store(tmp_path)
    reader = open_reader(tmp_path)
    cal = adapter or FileExportAdapter(SOURCE, "event", fixture_inputs(tmp_path) / "calendar.json")
    reader.register(cal, canary=canary)
    try:
        return check_drift(store.tasks(), reader, SOURCE, WINDOW, **kw)
    finally:
        reader.close()


def test_the_moved_event_is_reported_against_its_task(tmp_path: Path) -> None:
    found = drift(tmp_path)
    p4 = plant("P4")
    moved = [f for f in found.findings if f.kind == "CAL-DATE"]
    assert [(f.task_id, f.event_id) for f in moved] == [(p4["task"], p4["event"])]
    assert p4["task_due"] in moved[0].detail and p4["event_start_date"] in moved[0].detail
    assert found.not_checked is None
    report("T-KH-24 moved event reported", Rate(len(moved), 1))


def test_the_agreeing_link_and_the_unlinked_event_are_not_drift(tmp_path: Path) -> None:
    found = drift(tmp_path)
    reported_tasks = {f.task_id for f in found.findings}
    for ok in clean("calendar_agrees"):
        assert ok not in reported_tasks
    assert found.unlinked_events == clean("event_without_task")  # listed, never drift
    assert [f for f in found.findings if f.event_id in clean("event_without_task")] == []
    assert found.checked == 2  # the two open tasks that carry @cal
    report(
        "T-KH-24 clean links quiet",
        Rate(len(clean("calendar_agrees")), len(clean("calendar_agrees"))),
    )


def test_a_closed_task_is_not_compared(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.close("FX-003", evidence="walk:2026-11-16", by="owner")
    reader = open_reader(tmp_path)
    reader.register(
        FileExportAdapter(SOURCE, "event", fixture_inputs(tmp_path) / "calendar.json"),
        canary=CANARY,
    )
    found = check_drift(store.tasks(), reader, SOURCE, WINDOW)
    reader.close()
    assert [f for f in found.findings if f.kind == "CAL-DATE"] == []


# -- unreadable calendar -----------------------------------------------------------------


class Raising:
    item_kind, route, adapter, adapter_version, source = "event", "file-export", "x", "0", SOURCE

    def read(self, window: Window) -> AdapterRead:
        raise ConnectionError("503 backend unavailable")


class MetadataOnly(Raising):
    def read(self, window: Window) -> AdapterRead:
        return AdapterRead([], None, None, True)


class Truncated(Raising):
    def read(self, window: Window) -> AdapterRead:
        return AdapterRead(
            [
                RawItem(
                    "evt-b03",
                    "Department meeting",
                    None,
                    False,
                    {"start": "2026-12-15T10:00:00-05:00"},
                )
            ],
            "next-page",
        )


@pytest.mark.parametrize(
    ("adapter", "canary", "cause"),
    [
        (Raising(), CANARY, "503 backend unavailable"),
        (MetadataOnly(), CANARY, "canary"),
        (Truncated(), CANARY, "continuation"),
        (None, Canary("evt-not-there"), "canary evt-not-there not seen"),
        (None, None, "no canary"),
    ],
    ids=["raises", "metadata-only", "truncated", "canary-missing", "no-canary"],
)
def test_an_unreadable_calendar_is_not_checked_and_reports_nothing(
    tmp_path: Path, adapter: Any, canary: Canary | None, cause: str
) -> None:
    found = drift(tmp_path, adapter, canary=canary)
    assert found.not_checked is not None and cause in found.not_checked
    assert found.findings == [] and found.checked == 0 and found.unlinked_events == []
    assert found.describe().lower().startswith("not checked")


def test_the_unreadable_calendar_counts(tmp_path: Path) -> None:
    hit = 0
    for adapter, canary in ((Raising(), CANARY), (MetadataOnly(), CANARY), (None, Canary("nope"))):
        hit += int(drift(tmp_path, adapter, canary=canary).not_checked is not None)
    report("T-KH-24 unreadable calendar reported as not checked", Rate(hit, 3))
    assert hit == 3


def test_the_calendar_is_read_afresh_on_every_check(tmp_path: Path) -> None:
    assert "events" not in inspect.signature(check_drift).parameters
    path = fixture_inputs(tmp_path) / "calendar.json"
    counting = CountingAdapter(FileExportAdapter(SOURCE, "event", path))
    first = drift(tmp_path, counting)
    reads_after_first = counting.reads
    assert reads_after_first >= 1
    events = calendar_events(tmp_path)
    for e in events:
        if e["id"] == "evt-b01":
            e["start"] = "2026-12-10T09:00:00-05:00"  # the agreeing event moves
    write_calendar(path, events)
    second = drift(tmp_path, counting)  # the same adapter, asked again
    assert counting.reads > reads_after_first
    assert {f.task_id for f in first.findings} == {"FX-003"}
    assert {f.task_id for f in second.findings} == {"FX-003", "FX-002"}


def test_each_check_leaves_a_read_receipt(tmp_path: Path) -> None:
    drift(tmp_path)
    lines = (tmp_path / "data" / "reads.jsonl").read_text(encoding="utf-8").splitlines()
    kinds = [json.loads(ln)["data"]["kind"] for ln in lines]
    assert "read_receipt" in kinds


# -- events outside the window read ------------------------------------------------------


def test_an_event_missing_from_the_window_is_reported_unless_a_lookup_finds_it(
    tmp_path: Path,
) -> None:
    narrow = Window(datetime(2026, 11, 1, tzinfo=UTC), datetime(2026, 11, 30, tzinfo=UTC))

    def run(**kw: Any) -> DriftReport:
        store = make_store(tmp_path)
        reader = open_reader(tmp_path)
        reader.register(
            FileExportAdapter(SOURCE, "event", fixture_inputs(tmp_path) / "calendar.json"),
            canary=Canary("evt-b02"),
        )
        try:
            return check_drift(store.tasks(), reader, SOURCE, narrow, **kw)
        finally:
            reader.close()

    missing = [f for f in run().findings if f.kind == "CAL-MISSING"]
    assert [(f.task_id, f.event_id) for f in missing] == [("FX-002", "evt-b01")]
    assert "window" in missing[0].detail
    found = {"id": "evt-b01", "start": "2026-12-03T09:00:00-05:00", "summary": "Reading room visit"}
    ok = run(lookup=lambda eid: found if eid == "evt-b01" else None)
    assert [f for f in ok.findings if f.kind == "CAL-MISSING"] == []
    gone = run(lookup=lambda _eid: None)
    assert "gone" in next(f for f in gone.findings if f.kind == "CAL-MISSING").detail


# -- conflicts between events ------------------------------------------------------------


def timed(eid: str, start: str, end: str, summary: str = "Meeting") -> dict[str, Any]:
    return {"id": eid, "start": start, "end": end, "summary": summary}


def test_a_double_booking_is_reported_and_touching_or_all_day_events_are_not(
    tmp_path: Path,
) -> None:
    path = tmp_path / "cal.json"
    write_calendar(
        path,
        [
            timed("evt-a", "2026-11-20T10:00:00-05:00", "2026-11-20T11:00:00-05:00", "Seminar"),
            timed("evt-b", "2026-11-20T10:30:00-05:00", "2026-11-20T11:30:00-05:00", "Interview"),
            timed("evt-c", "2026-11-20T11:30:00-05:00", "2026-11-20T12:00:00-05:00", "Lunch"),
            timed("evt-d", "2026-11-20", "2026-11-21", "Conference day"),
            {
                "id": "evt-b03",
                "start": "2026-12-15T10:00:00-05:00",
                "summary": "Department meeting",
            },
        ],
    )
    found = drift(tmp_path, FileExportAdapter(SOURCE, "event", path))
    overlaps = [f for f in found.findings if f.kind == "CAL-OVERLAP"]
    assert [{f.event_id, f.other_event_id} for f in overlaps] == [{"evt-a", "evt-b"}]
    report("T-KH-24 double booking reported", Rate(len(overlaps), 1))


def test_the_fixture_calendar_has_no_double_booking(tmp_path: Path) -> None:
    assert [f for f in drift(tmp_path).findings if f.kind == "CAL-OVERLAP"] == []
    assert TODAY.isoformat() == "2026-11-16" and NOON.day == 16
