"""The calendar port: how the harness reads and, through the Write Gate, writes a calendar.

An adapter (the Google Calendar adapter is the first) offers the read methods below, and the
three writes. It is handed to `WriteGate.start`; callers see only the gate's guarded handle, on
which each write needs a one-time plan token. Reads return the provider's own event dictionaries
(an event has at least `id`, `status`, and `start` and `end` unless it is cancelled), so the
reader's calendar adapter can map them.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class CalendarReadPort(Protocol):
    def list_operations(self) -> list[str]: ...

    def token_scopes(self) -> list[str]: ...

    def list_calendars(self) -> Mapping[str, Any]: ...

    def list_events(
        self, *, calendar_id: str, start: str, end: str, page_token: str | None = None
    ) -> Mapping[str, Any]: ...

    def search_events(
        self, *, calendar_id: str, query: str, start: str, end: str, page_token: str | None = None
    ) -> Mapping[str, Any]: ...

    def get_event(self, *, calendar_id: str, event_id: str) -> Mapping[str, Any] | None: ...

    def list_changes(self, *, since: str) -> list[dict[str, str]]: ...


@runtime_checkable
class CalendarWritePort(Protocol):
    def create_event(self, *, calendar_id: str, event: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def update_event(
        self, *, calendar_id: str, event_id: str, event: Mapping[str, Any]
    ) -> Mapping[str, Any]: ...

    def delete_event(self, *, calendar_id: str, event_id: str) -> Mapping[str, Any]: ...


def read_contract_problems(
    port: CalendarReadPort,
    *,
    calendar_id: str,
    start: str,
    end: str,
    known_event_id: str,
    missing_event_id: str,
) -> list[str]:
    """What an adapter gets wrong about the read half of the port. Empty means it conforms.
    Makes real read calls: give it a replay or a stub, not an account, unless that is the point."""
    problems: list[str] = []
    ops = port.list_operations()
    if sorted(set(ops)) != sorted(ops) or not all(isinstance(o, str) for o in ops):
        problems.append("list_operations must be distinct strings")
    page = port.list_events(calendar_id=calendar_id, start=start, end=end)
    items = page.get("items")
    if not isinstance(items, list):
        problems.append("list_events must return an `items` list (a missing list is not empty)")
    else:
        for item in items:
            if "id" not in item or "status" not in item:
                problems.append(f"an event with no id or status: {item!r}")
    found = port.get_event(calendar_id=calendar_id, event_id=known_event_id)
    if found is None or found.get("id") != known_event_id:
        problems.append("get_event must return the event it was asked for")
    if port.get_event(calendar_id=calendar_id, event_id=missing_event_id) is not None:
        problems.append("get_event must return None for an event that is not there")
    return problems
