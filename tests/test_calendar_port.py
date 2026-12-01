"""The calendar port and its contract: the Google adapter conforms, and a stand-in that gets the
read half wrong is caught."""

from __future__ import annotations

from typing import Any

from gcal_world import RecordedGCal
from helpers_todos import WINDOW

from knowledgeharness.calendars import port as port_module
from knowledgeharness.calendars.google import GCAL_OPERATIONS, GoogleCalendarConnector
from knowledgeharness.calendars.port import (
    CalendarReadPort,
    CalendarWritePort,
)
from knowledgeharness.gate.profile import CONNECTOR_METHOD, READ_METHODS


def google() -> GoogleCalendarConnector:
    return GoogleCalendarConnector(
        RecordedGCal("read-events"), access_token="T", oauth_scopes=("openid",)
    )


def test_the_google_adapter_is_a_calendar_port() -> None:
    conn = google()
    assert isinstance(conn, CalendarReadPort) and isinstance(conn, CalendarWritePort)


def test_the_adapter_passes_the_read_contract_on_the_recordings() -> None:
    problems = port_module.read_contract_problems(
        google(),
        calendar_id="primary",
        start=WINDOW.start.isoformat(),
        end=WINDOW.end.isoformat(),
        known_event_id="evtb02",
        missing_event_id="nosuchevent",
    )
    assert problems == []


def test_the_adapters_methods_are_exactly_the_gates_view_of_a_calendar() -> None:
    gate_reads = set(READ_METHODS["cal"])
    gate_writes = {m for (n, m) in CONNECTOR_METHOD.values() if n == "cal"}
    offered = set(GCAL_OPERATIONS) - {"token_scopes"}
    assert offered == gate_reads | gate_writes


class Careless:
    """Gets the read half wrong: no items list, a made-up event for a missing id."""

    def list_operations(self) -> list[str]:
        return ["get_event", "get_event"]

    def list_events(self, **_kw: Any) -> dict[str, Any]:
        return {"kind": "calendar#events"}

    def get_event(self, *, calendar_id: str, event_id: str) -> dict[str, Any]:
        return {"id": event_id}


def test_a_careless_adapter_is_caught() -> None:
    problems = port_module.read_contract_problems(
        Careless(),  # type: ignore[arg-type]
        calendar_id="primary",
        start="2026-11-01T00:00:00+00:00",
        end="2027-01-01T00:00:00+00:00",
        known_event_id="evtb02",
        missing_event_id="nosuchevent",
    )
    assert len(problems) == 3
    assert any("distinct" in p for p in problems) and any("items" in p for p in problems)
    assert any("not there" in p for p in problems)
