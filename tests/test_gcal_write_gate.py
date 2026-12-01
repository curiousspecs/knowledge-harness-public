"""T-KH-23 as amended / KH-23: every calendar write goes through the Write Gate with a plan token.

The Google adapter sits behind the real gate; the transport is a recording stand-in
(`RecordedGCal`, the synthetic fixture `gcal-01`). A refused write is refused before any request
is made, and the transport's list of writes says so.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from gcal_world import RECORDINGS, RecordedGCal, ScriptedGCal, json_response
from helpers import report
from helpers_gate import (
    ATTENDED,
    GRANT,
    REF_OPS,
    attempts,
    make_profile,
    make_reference_manager,
    owned,
    refusals,
)

from knowledgeharness.calendars.google import GCAL_OPERATIONS, GoogleCalendarConnector
from knowledgeharness.clock import FixedClock
from knowledgeharness.gate import GateRefused, StartRefused, WriteGate, manifest_digest
from knowledgeharness.scoring import Rate

EVENTS_SCOPE = "https://www.googleapis.com/auth/calendar.events"
NEW_ID = "k3d8m2q1vh7n0p4r6s9t5u2b1c"
BODY = {
    "summary": "Draft the letter of intent for the archives fellowship",
    "start": {"date": "2026-11-27"},
    "end": {"date": "2026-11-28"},
    "description": "Task FX-001",
    "extendedProperties": {"private": {"harness_task": "FX-001"}},
}
CHANGE = {"start": {"date": "2026-11-30"}, "end": {"date": "2026-12-01"}}
EVIDENCE = "task FX-001"


def start(
    tmp_path: Path,
    clock: FixedClock,
    transport: Any,
    scopes: tuple[str, ...] = (EVENTS_SCOPE,),
    **kw: Any,
) -> tuple[WriteGate, GoogleCalendarConnector]:
    conn = GoogleCalendarConnector(transport, access_token="TESTTOKEN", oauth_scopes=scopes)
    ref, _items = make_reference_manager()
    profile = make_profile(
        tmp_path,
        manifest_pins={"cal": manifest_digest(GCAL_OPERATIONS), "ref": manifest_digest(REF_OPS)},
        **kw,
    )
    gate = WriteGate.start(
        profile, tmp_path / "data", {"cal": conn, "ref": ref}, clock=clock, run_id="run-TEST"
    )
    return gate, conn


def test_a_write_without_a_plan_token_is_refused_and_nothing_is_sent(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = ScriptedGCal([])
    gate, _conn = start(tmp_path, clock, fake)
    cal = gate.connector("cal")
    with pytest.raises(GateRefused) as info:
        cal.create_event(calendar_id="primary", event=BODY)
    assert info.value.rule == "no-plan-token"
    with pytest.raises(GateRefused):
        cal.update_event(calendar_id="primary", event_id=NEW_ID, event=CHANGE)
    with pytest.raises(GateRefused):
        cal.delete_event(calendar_id="primary", event_id=NEW_ID)
    assert fake.requests == []
    assert [r["rule"] for r in refusals(tmp_path / "data")] == ["no-plan-token"] * 3
    report("T-KH-23 calendar writes without a plan token refused", Rate(3, 3))


def test_a_token_for_other_arguments_is_refused(tmp_path: Path, clock: FixedClock) -> None:
    fake = RecordedGCal("write-lifecycle")
    gate, _conn = start(tmp_path, clock, fake)
    plan = gate.plan(
        "cal.create_event",
        {"calendar_id": "primary", "event": BODY},
        approval=GRANT,
        caller=ATTENDED,
        evidence=EVIDENCE,
    )
    with pytest.raises(GateRefused) as info:
        gate.connector("cal").create_event(
            plan_token=plan.token,
            calendar_id="primary",
            event={**BODY, "summary": "Something else"},
        )
    assert info.value.rule == "bad-plan-token" and fake.writes() == []


def test_an_event_with_attendees_cannot_be_created(tmp_path: Path, clock: FixedClock) -> None:
    fake = ScriptedGCal([])
    gate, conn = start(tmp_path, clock, fake)
    with_guests = {**BODY, "attendees": [{"email": "someone@example.invalid"}]}
    with pytest.raises(GateRefused) as info:
        gate.plan(
            "cal.create_event",
            {"calendar_id": "primary", "event": with_guests},
            approval=GRANT,
            caller=ATTENDED,
            evidence=EVIDENCE,
        )
    assert info.value.rule == "has-attendees"
    # and the connector itself has no path to it either, whoever holds it
    from knowledgeharness.calendars.google import GCalRefused

    with pytest.raises(GCalRefused):
        conn.create_event(calendar_id="primary", event=with_guests)
    assert fake.requests == []
    report("T-KH-23 event with attendees cannot be created", Rate(2, 2))


def test_an_event_that_has_guests_or_another_organiser_is_not_updated(
    tmp_path: Path, clock: FixedClock
) -> None:
    page2 = json.loads(
        (RECORDINGS / "read-events" / "03-events-list-page-2.json").read_text(encoding="utf-8")
    )
    guests = next(e for e in page2["response"]["body"]["items"] if e["id"] == "evtb03")
    fake = ScriptedGCal([json_response(200, guests)])
    gate, _conn = start(tmp_path, clock, fake)
    with pytest.raises(GateRefused) as info:
        gate.plan(
            "cal.update_event",
            {"calendar_id": "primary", "event_id": "evtb03", "event": {"summary": "Moved"}},
            approval=GRANT,
            caller=ATTENDED,
            evidence=EVIDENCE,
        )
    assert info.value.rule == "has-attendees"
    assert [r.method for r in fake.requests] == ["GET"]  # the read that told it so; no write


def test_an_event_the_harness_did_not_create_is_not_deleted(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = ScriptedGCal([])
    gate, _conn = start(tmp_path, clock, fake)
    with pytest.raises(GateRefused) as info:
        gate.plan(
            "cal.delete_own_event",
            {"calendar_id": "primary", "event_id": "evtb02"},
            approval=GRANT,
            caller=ATTENDED,
        )
    assert info.value.rule == "not-owned-event" and fake.requests == []


def test_an_operation_the_connector_does_not_have_has_no_code_path(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = ScriptedGCal([])
    gate, _conn = start(tmp_path, clock, fake)
    for method in ("respond", "set_attendees", "quick_add", "move_event"):
        with pytest.raises(GateRefused):
            getattr(gate.connector("cal"), method)(calendar_id="primary", event_id="x")
    assert fake.requests == []


def test_the_whole_lifecycle_goes_through_the_gate_with_a_token_each(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = RecordedGCal("write-lifecycle")
    gate, _conn = start(tmp_path, clock, fake)
    created = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": BODY},
        approval=GRANT,
        caller=ATTENDED,
        evidence=EVIDENCE,
    )
    assert created.provider_ref == NEW_ID and created.readback is True
    updated = gate.execute(
        "cal.update_event",
        {"calendar_id": "primary", "event_id": NEW_ID, "event": CHANGE},
        approval=GRANT,
        caller=ATTENDED,
        evidence=EVIDENCE,
    )
    assert updated.readback is True
    deleted = gate.execute(
        "cal.delete_own_event",
        {"calendar_id": "primary", "event_id": NEW_ID},
        approval=GRANT,
        caller=ATTENDED,
    )
    assert deleted.readback is True
    gate.close()
    writes = fake.writes()
    assert [(w.method, w.path.rsplit("/", 1)[-1]) for w in writes] == [
        ("POST", "events"),
        ("PATCH", NEW_ID),
        ("DELETE", NEW_ID),
    ]
    assert all(w.query == {"sendUpdates": "none"} for w in writes)
    assert writes[0].json == BODY and writes[1].json == CHANGE and writes[2].body is None
    assert all(r.headers["authorization"] == "Bearer TESTTOKEN" for r in fake.requests)
    assert fake.left() == 0  # every recording was used: no request the fixture did not expect
    data = tmp_path / "data"
    assert [
        (a["requested_operation"], a["decision"])
        for a in attempts(data)
        if a["kind"] == "write_attempt"
    ] == [
        ("cal.create_event", "ALLOWED"),
        ("cal.update_event", "ALLOWED"),
        ("cal.delete_own_event", "ALLOWED"),
    ]
    assert [(o["event"], o["readback"]) for o in owned(data)] == [
        ("CREATED", "yes"),
        ("UPDATED", "yes"),
        ("DELETED", "yes"),
    ]
    assert refusals(data) == []


def test_every_request_in_a_session_is_recorded_reads_included(
    tmp_path: Path, clock: FixedClock
) -> None:
    fake = RecordedGCal("write-lifecycle")
    gate, _conn = start(tmp_path, clock, fake)
    gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": BODY},
        approval=GRANT,
        caller=ATTENDED,
        evidence=EVIDENCE,
    )
    assert [r.method for r in fake.requests] == ["POST", "GET"]  # the create and its read-back
    assert gate.connector("cal").get_event(calendar_id="primary", event_id=NEW_ID)["id"] == NEW_ID
    assert [r.method for r in fake.requests] == ["POST", "GET", "GET"]


def test_a_readback_that_differs_is_recorded_as_not_matching(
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
    out = gate.execute(
        "cal.create_event",
        {"calendar_id": "primary", "event": BODY},
        approval=GRANT,
        caller=ATTENDED,
        evidence=EVIDENCE,
    )
    assert out.readback is False
    assert [o["readback"] for o in owned(tmp_path / "data")] == ["no"]


# -- the start checks --------------------------------------------------------------------


def test_a_token_wider_than_the_profile_allows_stops_the_run(
    tmp_path: Path, clock: FixedClock
) -> None:
    wide = (EVENTS_SCOPE, "https://www.googleapis.com/auth/calendar")
    with pytest.raises(StartRefused, match=r"calendar\.full"):
        start(tmp_path, clock, ScriptedGCal([]), scopes=wide)
    with pytest.raises(StartRefused, match="drive"):
        start(
            tmp_path,
            clock,
            ScriptedGCal([]),
            scopes=(EVENTS_SCOPE, "https://www.googleapis.com/auth/drive"),
        )
    assert not (tmp_path / "data" / "writes.jsonl").exists()  # nothing written


def test_a_changed_manifest_stops_the_run(tmp_path: Path, clock: FixedClock) -> None:
    conn = GoogleCalendarConnector(ScriptedGCal([]), access_token="T", oauth_scopes=(EVENTS_SCOPE,))
    ref, _ = make_reference_manager()
    profile = make_profile(
        tmp_path,
        manifest_pins={
            "cal": manifest_digest([*GCAL_OPERATIONS, "respond"]),
            "ref": manifest_digest(REF_OPS),
        },
    )
    with pytest.raises(StartRefused, match="manifest changed"):
        WriteGate.start(
            profile, tmp_path / "data", {"cal": conn, "ref": ref}, clock=clock, run_id="run-TEST"
        )
