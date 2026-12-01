"""Rebuild fixtures/gcal-01/input/recordings: SYNTHETIC Google Calendar API v3 responses.

Nothing here was recorded from Google. Each file is written by hand from the v3 resource shapes
(CalendarList, Events list, Events get, insert, patch, delete) so the adapter can be built and
tested with no network call. Every id, address and name is invented. Standard library only.

A recording is `{"request": {"method", "path", "query"}, "response": {"status", "headers",
"body"}}`. A scenario is a folder; its files are replayed in file-name order, one per request,
matched on method, path and query. A request with no recording left is a test failure.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parents[1] / "gcal-01" / "input" / "recordings"

CAL = "primary"
NEW_ID = "k3d8m2q1vh7n0p4r6s9t5u2b1c"
PAGE2 = "synthetic-page-token-2"
JSON_HDR = {"content-type": "application/json; charset=UTF-8"}
SELF = {"email": "owner@example.invalid", "self": True}
OTHER = {"email": "chair@example.invalid"}


def event(eid: str, summary: str, start: dict[str, str], end: dict[str, str], **extra: Any) -> Any:
    body: dict[str, Any] = {
        "kind": "calendar#event",
        "etag": f'"synthetic-etag-{eid[:6]}"',
        "id": eid,
        "status": "confirmed",
        "htmlLink": f"https://www.google.com/calendar/event?eid=synthetic-{eid[:6]}",
        "created": "2026-10-01T09:00:00.000Z",
        "updated": "2026-11-10T09:30:00.000Z",
        "summary": summary,
        "creator": SELF,
        "organizer": {**SELF, "displayName": "Owner Calendar"},
        "start": start,
        "end": end,
        "iCalUID": f"{eid}@google.com",
        "sequence": 0,
        "reminders": {"useDefault": True},
        "eventType": "default",
    }
    body.update(extra)
    return body


def timed(day: str, hour: int, hours: int = 1) -> tuple[dict[str, str], dict[str, str]]:
    tz = "America/New_York"
    return (
        {"dateTime": f"{day}T{hour:02d}:00:00-05:00", "timeZone": tz},
        {"dateTime": f"{day}T{hour + hours:02d}:00:00-05:00", "timeZone": tz},
    )


def listing(items: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    return {
        "kind": "calendar#events",
        "etag": '"synthetic-list-etag"',
        "summary": "Owner Calendar",
        "description": "",
        "updated": "2026-11-10T09:30:00.000Z",
        "timeZone": "America/New_York",
        "accessRole": "owner",
        "defaultReminders": [{"method": "popup", "minutes": 10}],
        "items": items,
        **extra,
    }


def error(code: int, reason: str, message: str) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "errors": [{"message": message, "domain": "global", "reason": reason}],
            "status": reason.upper(),
        }
    }


def rec(
    method: str, path: str, query: dict[str, str], status: int, body: Any, headers: Any = None
) -> dict[str, Any]:
    return {
        "request": {"method": method, "path": path, "query": query},
        "response": {
            "status": status,
            "headers": JSON_HDR if headers is None else headers,
            "body": body,
        },
    }


WINDOW = {
    "timeMin": "2026-11-01T00:00:00+00:00",
    "timeMax": "2027-01-01T00:00:00+00:00",
    "singleEvents": "true",
    "orderBy": "startTime",
    "maxResults": "250",
}
EVENTS = f"/calendar/v3/calendars/{CAL}/events"

b01 = event("evtb01", "Reading room visit, Marlow Green", *timed("2026-12-03", 9, 6))
b02 = event("evtb02", "Panel talk at the small-archives meeting", *timed("2026-11-24", 14))
guests = event(
    "evtb03",
    "Department meeting",
    *timed("2026-12-15", 10),
    organizer={**OTHER, "displayName": "Department Chair"},
    attendees=[
        {**OTHER, "responseStatus": "accepted", "organizer": True},
        {**SELF, "responseStatus": "accepted"},
        {"email": "colleague@example.invalid", "responseStatus": "needsAction"},
    ],
)
allday = event(
    "evtb04",
    "Fellowship application due",
    {"date": "2026-11-27"},
    {"date": "2026-11-28"},
    transparency="transparent",
)
long_text = event(
    "evtb05",
    "Archive open day",
    *timed("2026-12-10", 11, 2),
    description="x" * 40,
)

NEW_BODY = event(
    NEW_ID,
    "Draft the letter of intent for the archives fellowship",
    {"date": "2026-11-27"},
    {"date": "2026-11-28"},
    description="Task FX-001",
    extendedProperties={"private": {"harness_task": "FX-001"}},
    created="2026-11-16T12:00:00.000Z",
    updated="2026-11-16T12:00:00.000Z",
)
PATCHED = {
    **NEW_BODY,
    "start": {"date": "2026-11-30"},
    "end": {"date": "2026-12-01"},
    "sequence": 1,
    "updated": "2026-11-16T12:05:00.000Z",
}
CANCELLED = {
    "kind": "calendar#event",
    "etag": '"synthetic-etag-cancelled"',
    "id": NEW_ID,
    "status": "cancelled",
}
ENTRY = {
    "kind": "calendar#calendarListEntry",
    "etag": '"synthetic-entry-etag"',
    "id": "owner@example.invalid",
    "summary": "owner@example.invalid",
    "timeZone": "America/New_York",
    "colorId": "14",
    "backgroundColor": "#9fe1e7",
    "foregroundColor": "#000000",
    "selected": True,
    "accessRole": "owner",
    "defaultReminders": [{"method": "popup", "minutes": 10}],
    "primary": True,
    "conferenceProperties": {"allowedConferenceSolutionTypes": ["hangoutsMeet"]},
}
ENTRY2 = {**ENTRY, "id": "fellowship@group.example.invalid", "summary": "Fellowship",
          "accessRole": "writer", "primary": False}  # fmt: skip

SCENARIOS: dict[str, list[tuple[str, dict[str, Any]]]] = {
    "read-events": [
        (
            "01-calendar-list",
            rec(
                "GET",
                "/calendar/v3/users/me/calendarList",
                {},
                200,
                {
                    "kind": "calendar#calendarList",
                    "etag": '"synthetic-cl-etag"',
                    "items": [ENTRY, ENTRY2],
                },
            ),
        ),
        (
            "02-events-list-page-1",
            rec(
                "GET",
                EVENTS,
                WINDOW,
                200,
                listing([b02, allday], nextPageToken=PAGE2),
            ),
        ),
        (
            "03-events-list-page-2",
            rec("GET", EVENTS, {**WINDOW, "pageToken": PAGE2}, 200, listing([b01, guests])),
        ),
        ("04-events-get", rec("GET", f"{EVENTS}/evtb02", {}, 200, b02)),
        (
            "05-events-get-not-found",
            rec("GET", f"{EVENTS}/nosuchevent", {}, 404, error(404, "notFound", "Not Found")),
        ),
        (
            "06-events-list-search",
            rec("GET", EVENTS, {**WINDOW, "q": "archive"}, 200, listing([long_text])),
        ),
        (
            "07-events-list-empty",
            rec(
                "GET",
                "/calendar/v3/calendars/empty%40example.invalid/events",
                WINDOW,
                200,
                {**listing([]), "summary": "Empty"},
            ),
        ),
        (
            "08-events-list-changes",
            rec(
                "GET",
                EVENTS,
                {
                    "updatedMin": "2026-11-15T00:00:00+00:00",
                    "showDeleted": "true",
                    "singleEvents": "true",
                    "maxResults": "250",
                },
                200,
                listing(
                    [
                        {**PATCHED, "id": "evtnew1", "created": "2026-11-15T10:00:00.000Z"},
                        {**b02, "updated": "2026-11-15T11:00:00.000Z"},
                        {**CANCELLED, "id": "evtgone1"},
                    ]
                ),
            ),
        ),
    ],
    "write-lifecycle": [
        (
            "01-insert",
            rec("POST", EVENTS, {"sendUpdates": "none"}, 200, NEW_BODY),
        ),
        ("02-get-after-insert", rec("GET", f"{EVENTS}/{NEW_ID}", {}, 200, NEW_BODY)),
        ("03-get-before-patch", rec("GET", f"{EVENTS}/{NEW_ID}", {}, 200, NEW_BODY)),
        (
            "04-patch",
            rec("PATCH", f"{EVENTS}/{NEW_ID}", {"sendUpdates": "none"}, 200, PATCHED),
        ),
        ("05-get-after-patch", rec("GET", f"{EVENTS}/{NEW_ID}", {}, 200, PATCHED)),
        (
            "06-delete",
            rec("DELETE", f"{EVENTS}/{NEW_ID}", {"sendUpdates": "none"}, 204, "", {}),
        ),
        ("07-get-after-delete", rec("GET", f"{EVENTS}/{NEW_ID}", {}, 200, CANCELLED)),
    ],
    "errors": [
        (
            "01-unauthorized",
            rec("GET", f"{EVENTS}/evtb02", {}, 401, error(401, "authError", "Invalid Credentials")),
        ),
        (
            "02-forbidden",
            rec("GET", f"{EVENTS}/evtb02", {}, 403, error(403, "forbidden", "Forbidden")),
        ),
        (
            "03-rate-limited",
            rec(
                "GET",
                f"{EVENTS}/evtb02",
                {},
                429,
                error(429, "rateLimitExceeded", "Rate Limit Exceeded"),
                {**JSON_HDR, "retry-after": "30"},
            ),
        ),
        (
            "04-backend",
            rec(
                "GET",
                f"{EVENTS}/evtb02",
                {},
                503,
                error(503, "backendError", "Backend Error"),
            ),
        ),
        (
            "05-gone",
            rec(
                "GET",
                f"{EVENTS}/evtgone1",
                {},
                410,
                error(410, "deleted", "Resource has been deleted"),
            ),
        ),
        (
            "06-not-json",
            rec(
                "GET",
                f"{EVENTS}/evtb02",
                {},
                200,
                "<html>proxy login</html>",
                {"content-type": "text/html"},
            ),
        ),
    ],
}


def main() -> None:
    for scenario, files in SCENARIOS.items():
        folder = OUT / scenario
        folder.mkdir(parents=True, exist_ok=True)
        for name, recording in files:
            text = json.dumps(recording, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
            (folder / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
