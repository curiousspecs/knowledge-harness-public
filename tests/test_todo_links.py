"""KH-24 / KH-63: a task is linked to a calendar event (`@cal`), the event is created only through
the Write Gate, and the link is made only when the event read back as written."""

from __future__ import annotations

from pathlib import Path

import pytest
from gcal_world import RecordedGCal, ScriptedGCal, json_response
from helpers_gate import ATTENDED, GRANT
from helpers_todos import line_of, list_text, make_store
from test_gcal_write_gate import BODY, EVENTS_SCOPE, NEW_ID, start

from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import GateRefused
from knowledgeharness.todos.links import LinkRefused, event_for_task, mirror_task_to_event


def test_the_event_for_a_task_is_an_all_day_event_on_its_due_date(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    assert event_for_task(store.task("FX-001")) == BODY
    with pytest.raises(LinkRefused, match="no due date"):
        event_for_task(store.task("FX-008"))
    with pytest.raises(LinkRefused, match="gate"):
        event_for_task(store.task("FX-G002"))


def test_mirroring_creates_the_event_through_the_gate_and_records_the_link(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = RecordedGCal("write-lifecycle")
    gate, _conn = start(tmp_path, clock, fake)
    store = make_store(tmp_path)
    event_id = mirror_task_to_event(
        gate, store, "FX-001", calendar_id="primary", caller=ATTENDED, approval=GRANT
    )
    assert event_id == NEW_ID
    assert f"@cal:{NEW_ID}" in line_of(list_text(store.folder), "FX-001")
    (post,) = fake.writes()
    assert post.method == "POST" and post.json == BODY and post.query == {"sendUpdates": "none"}
    assert any("FX-001" in ln and "cal" in ln for ln in store.history_lines())


def test_a_task_already_linked_or_without_a_date_is_not_mirrored(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = ScriptedGCal([])
    gate, _conn = start(tmp_path, clock, fake)
    store = make_store(tmp_path)
    for task_id, why in (
        ("FX-003", "already linked"),
        ("FX-008", "no due date"),
        ("FX-016", "closed"),
    ):
        with pytest.raises(LinkRefused, match=why):
            mirror_task_to_event(
                gate, store, task_id, calendar_id="primary", caller=ATTENDED, approval=GRANT
            )
    assert fake.requests == []


def test_without_a_grant_nothing_is_created_and_no_link_is_made(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = ScriptedGCal([])
    gate, _conn = start(tmp_path, clock, fake)
    store = make_store(tmp_path)
    before = (store.folder / "FX.md").read_bytes()
    with pytest.raises(GateRefused):
        mirror_task_to_event(
            gate, store, "FX-001", calendar_id="primary", caller=ATTENDED, approval="grant:unknown"
        )
    assert fake.requests == [] and (store.folder / "FX.md").read_bytes() == before


def test_a_link_is_not_made_when_the_event_does_not_read_back_as_written(
    tmp_path: Path, clock: FixedClock
) -> None:
    echoed = {
        "id": NEW_ID,
        "status": "confirmed",
        "summary": "Something else",
        "start": {"date": "2026-11-27"},
        "end": {"date": "2026-11-28"},
    }
    fake = ScriptedGCal([json_response(200, echoed), json_response(200, echoed)])
    gate, _conn = start(tmp_path, clock, fake)
    store = make_store(tmp_path)
    before = (store.folder / "FX.md").read_bytes()
    with pytest.raises(LinkRefused, match="read back"):
        mirror_task_to_event(
            gate, store, "FX-001", calendar_id="primary", caller=ATTENDED, approval=GRANT
        )
    assert (store.folder / "FX.md").read_bytes() == before
    assert EVENTS_SCOPE.endswith("calendar.events")
