"""Increment T: the Google Calendar adapter, against synthetic recorded responses.

Nothing here reaches Google. `RecordedGCal` replays `fixtures/gcal-01`, which was written by hand
from the v3 resource shapes; every request the adapter sends is recorded, and a request nothing was
recorded for fails the test. The adapter has not met the real API.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from gcal_world import RECORDINGS, RecordedGCal, ScriptedGCal, json_response
from helpers import report
from helpers_todos import NOON, WINDOW, make_store, open_reader

from knowledgeharness.calendars.google import (
    GCAL_OPERATIONS,
    GCalError,
    GCalRefused,
    GoogleCalendarConnector,
    event_problem,
    scopes_from_oauth,
)
from knowledgeharness.clock import FixedClock
from knowledgeharness.reader.adapters import CalendarListAdapter
from knowledgeharness.reader.items import Canary
from knowledgeharness.scoring import Rate

EVENTS_ROOT = "/calendar/v3/calendars/primary/events"
EVENTS_SCOPE = "https://www.googleapis.com/auth/calendar.events"
READ_SCOPE = "https://www.googleapis.com/auth/calendar.readonly"
NEW_ID = "k3d8m2q1vh7n0p4r6s9t5u2b1c"


def connector(
    transport: Any, scopes: tuple[str, ...] = (EVENTS_SCOPE,), **kw: Any
) -> GoogleCalendarConnector:
    return GoogleCalendarConnector(transport, access_token="TESTTOKEN", oauth_scopes=scopes, **kw)


# -- reads ------------------------------------------------------------------------------


def test_events_are_listed_in_pages_through_the_reader_and_the_probe_sees_the_canary(
    tmp_path: Path,
) -> None:
    fake = RecordedGCal("read-events")
    adapter = CalendarListAdapter(connector(fake), "primary")
    reader = open_reader(tmp_path)
    reader.register(adapter, canary=Canary("evtb02"))
    result = reader.read(WINDOW)
    reader.close()
    (receipt,) = result.receipts
    assert receipt.outcome == "READ-WITH-ITEMS" and receipt.probe["seen"] is True
    items = {i.source_id: i for i in result.items}
    assert set(items) >= {"evtb02", "evtb04", "evtb01", "evtb03"}
    assert items["evtb04"].all_day is True and items["evtb02"].all_day is False
    assert items["evtb03"].attendee_count == 3 and items["evtb03"].organiser_is_owner is False
    assert items["evtb02"].organiser_is_owner is True and items["evtb02"].tz == "America/New_York"
    first = fake.requests[0]
    assert first.method == "GET" and first.path == EVENTS_ROOT
    assert first.query["singleEvents"] == "true" and first.query["orderBy"] == "startTime"
    assert first.query["timeMin"].startswith("2026-11-01") and first.query["maxResults"] == "250"
    assert first.headers["authorization"] == "Bearer TESTTOKEN"
    assert fake.requests[1].query["pageToken"] == "synthetic-page-token-2"


def test_a_listing_with_a_page_left_is_partial_not_complete(tmp_path: Path) -> None:
    fake = RecordedGCal("read-events")
    adapter = CalendarListAdapter(connector(fake), "primary", max_pages=1)
    reader = open_reader(tmp_path)
    reader.register(adapter, canary=None)
    (receipt,) = reader.read(WINDOW).receipts
    reader.close()
    assert receipt.outcome == "PARTIAL" and "continuation" in receipt.cause


def test_get_event_returns_the_resource_and_none_for_a_missing_one() -> None:
    fake = RecordedGCal("read-events")
    conn = connector(fake)
    got = conn.get_event(calendar_id="primary", event_id="evtb02")
    assert got is not None and got["kind"] == "calendar#event" and got["id"] == "evtb02"
    assert conn.get_event(calendar_id="primary", event_id="nosuchevent") is None


def test_a_calendar_id_is_quoted_in_the_path() -> None:
    fake = RecordedGCal("read-events")
    conn = connector(fake)
    page = conn.list_events(
        calendar_id="empty@example.invalid",
        start=WINDOW.start.isoformat(),
        end=WINDOW.end.isoformat(),
    )
    assert page["items"] == [] and "%40" in fake.requests[0].url


def test_the_calendar_list_and_a_search_are_reads() -> None:
    fake = RecordedGCal("read-events")
    conn = connector(fake)
    assert [c["id"] for c in conn.list_calendars()["items"]] == [
        "owner@example.invalid",
        "fellowship@group.example.invalid",
    ]
    found = conn.search_events(
        calendar_id="primary",
        query="archive",
        start=WINDOW.start.isoformat(),
        end=WINDOW.end.isoformat(),
    )
    assert [e["id"] for e in found["items"]] == ["evtb05"] and fake.requests[-1].query[
        "q"
    ] == "archive"
    assert fake.writes() == []


def test_changes_since_a_time_are_classified_for_reconciliation() -> None:
    from knowledgeharness.gate import fetch_changes

    fake = RecordedGCal("read-events")
    since = datetime(2026, 11, 15, tzinfo=UTC)
    changes = fetch_changes(connector(fake), "gcal:primary", since=since)
    assert {(c.event_id, c.change) for c in changes} == {
        ("evtnew1", "created"),
        ("evtb02", "updated"),
        ("evtgone1", "deleted"),
    }
    req = fake.requests[0]
    assert req.query["showDeleted"] == "true" and req.query["updatedMin"].startswith("2026-11-15")


def test_every_failure_is_an_error_with_its_status_and_none_is_retried() -> None:
    fake = RecordedGCal("errors")
    conn = connector(fake)
    seen: list[tuple[int | None, str]] = []
    for _ in range(4):
        with pytest.raises(GCalError) as info:
            conn.get_event(calendar_id="primary", event_id="evtb02")
        seen.append((info.value.status, info.value.reason))
    assert seen == [
        (401, "authError"),
        (403, "forbidden"),
        (429, "rateLimitExceeded"),
        (503, "backendError"),
    ]
    assert len(fake.requests) == 4  # one attempt each
    assert fake.left() == 2
    assert conn.get_event(calendar_id="primary", event_id="evtgone1") is None  # 410: gone
    with pytest.raises(GCalError, match="not JSON"):
        conn.get_event(calendar_id="primary", event_id="evtb02")


def test_a_rate_limit_carries_its_retry_after() -> None:
    conn = connector(RecordedGCal("errors"))
    for _ in range(2):
        with pytest.raises(GCalError):
            conn.get_event(calendar_id="primary", event_id="evtb02")
    with pytest.raises(GCalError) as info:
        conn.get_event(calendar_id="primary", event_id="evtb02")
    assert info.value.retry_after == 30


# -- the manifest and the token's scopes ------------------------------------------------


def test_the_manifest_offers_no_attendee_response_or_account_operation() -> None:
    ops = set(connector(ScriptedGCal([])).list_operations())
    assert ops == set(GCAL_OPERATIONS)
    assert {"create_event", "update_event", "delete_event", "get_event", "list_events"} <= ops
    for never in (
        "respond",
        "move",
        "quick_add",
        "import_event",
        "watch",
        "set_attendees",
        "clear",
        "insert_calendar",
    ):
        assert never not in ops
    assert not hasattr(connector(ScriptedGCal([])), "respond")


def test_oauth_scopes_are_named_in_the_profiles_vocabulary_and_a_wider_one_keeps_its_name() -> None:
    assert scopes_from_oauth([EVENTS_SCOPE]) == ["calendar.events"]
    assert scopes_from_oauth([READ_SCOPE]) == ["calendar.read"]
    assert scopes_from_oauth([EVENTS_SCOPE, "https://www.googleapis.com/auth/calendar"]) == [
        "calendar.events",
        "calendar.full",
    ]
    wide = scopes_from_oauth(["https://www.googleapis.com/auth/drive"])
    assert wide == ["https://www.googleapis.com/auth/drive"] and "calendar.events" not in wide
    assert scopes_from_oauth(["openid", "email"]) == ["openid", "email"]  # nothing is dropped
    assert connector(ScriptedGCal([]), scopes=(EVENTS_SCOPE,)).token_scopes() == ["calendar.events"]


# -- the event guard (defence in depth behind the Write Gate) ---------------------------------


@pytest.mark.parametrize(
    "event",
    [
        {"summary": "x", "attendees": [{"email": "a@example.invalid"}]},
        {"summary": "x", "attendees": []},
        {"summary": "x", "sendUpdates": "all"},
        {
            "summary": "x",
            "extendedProperties": {"private": {"guests": 1}},
            "guestsCanInviteOthers": True,
        },
        {"summary": "x", "conferenceData": {"createRequest": {"requestId": "r"}}},
        {"summary": "x", "organizer": {"email": "someone@example.invalid"}},
    ],
)
def test_an_event_with_guests_or_an_invitation_has_no_code_path(event: dict[str, Any]) -> None:
    assert event_problem(event) is not None
    fake = ScriptedGCal([])
    conn = connector(fake)
    with pytest.raises(GCalRefused):
        conn.create_event(calendar_id="primary", event=event)
    with pytest.raises(GCalRefused):
        conn.update_event(calendar_id="primary", event_id="abc", event=event)
    assert fake.requests == []  # refused before any request was made


def test_a_plain_event_passes_the_guard() -> None:
    assert (
        event_problem(
            {"summary": "x", "start": {"date": "2026-11-27"}, "end": {"date": "2026-11-28"}}
        )
        is None
    )


# -- the fixture itself -----------------------------------------------------------------


def _recordings() -> list[tuple[str, dict[str, Any]]]:
    return [
        (str(p.relative_to(RECORDINGS)), json.loads(p.read_text(encoding="utf-8")))
        for p in sorted(RECORDINGS.rglob("*.json"))
    ]


def test_the_recordings_have_the_v3_resource_shapes_and_say_they_are_synthetic() -> None:
    readme = (RECORDINGS.parents[1] / "truth" / "README.md").read_text(encoding="utf-8")
    assert "SYNTHETIC" in readme and "not recorded from Google" in readme
    required = {
        "calendar#event": {"id", "status", "etag"},
        "calendar#events": {"items", "etag", "summary", "timeZone", "accessRole"},
        "calendar#calendarList": {"items", "etag"},
        "calendar#calendarListEntry": {"id", "summary", "accessRole"},
    }
    checked = 0
    for name, rec in _recordings():
        assert set(rec) == {"request", "response"}, name
        assert set(rec["request"]) == {"method", "path", "query"}, name
        body = rec["response"]["body"]
        if isinstance(body, dict) and "kind" in body:
            assert set(required[body["kind"]]) <= set(body), name
            checked += 1
        if isinstance(body, dict) and body.get("kind") == "calendar#events":
            for item in body["items"]:
                assert item["kind"] == "calendar#event" and "id" in item
                if item.get("status") != "cancelled":
                    assert {"start", "end", "created", "updated", "iCalUID"} <= set(item)
        if isinstance(body, dict) and "error" in body:
            err = body["error"]
            assert {"code", "message", "errors"} <= set(err) and err["code"] == rec["response"][
                "status"
            ]
    assert checked >= 10
    report("gcal-01 recordings carry their resource shapes", Rate(checked, checked))


def test_every_write_in_the_recordings_asks_for_no_notification() -> None:
    writes = [rec for _n, rec in _recordings() if rec["request"]["method"] != "GET"]
    assert len(writes) == 3
    assert all(w["request"]["query"] == {"sendUpdates": "none"} for w in writes)


def test_the_clock_the_other_tests_use_is_noon_on_the_reference_date() -> None:
    assert FixedClock(NOON).now().day == 16 and make_store is not None
    assert json_response(200, {}).status == 200
