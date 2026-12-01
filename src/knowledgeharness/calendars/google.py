"""The Google Calendar adapter (increment T): reads, and create / update / delete through the
Write Gate. It talks to Google's Calendar API v3 through a transport it is given; this increment
ships no transport that opens a socket, so the adapter has met recorded, synthetic responses
(`fixtures/gcal-01`) and never the real API.

Handed to `WriteGate.start` and to nothing else. The gate gives callers a guarded handle on which
each write needs a one-time plan token. The connector offers no way to respond to an invitation,
set attendees, move an event, quick-add, import or watch: such a call has no code path. As a second
barrier behind the gate it refuses an event body that carries attendees, a notification setting or
conference data, and every write asks Google not to notify anyone (`sendUpdates=none`).

Every method takes keyword arguments, the way the gate and the reader call it. Reads return
Google's own resource dictionaries. Nothing is retried: one request, one answer.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from urllib.parse import quote, urlencode

BASE_URL = "https://www.googleapis.com"
SCOPE_PREFIX = "https://www.googleapis.com/auth/"

# What this connector offers: the gate pins the digest of this list (docs/21 section 3.5).
GCAL_OPERATIONS = (
    "create_event",
    "delete_event",
    "get_event",
    "list_calendars",
    "list_changes",
    "list_events",
    "search_events",
    "token_scopes",
    "update_event",
)

_SCOPE_NAMES = {
    f"{SCOPE_PREFIX}calendar.events": "calendar.events",
    f"{SCOPE_PREFIX}calendar.events.readonly": "calendar.events.read",
    f"{SCOPE_PREFIX}calendar.readonly": "calendar.read",
    f"{SCOPE_PREFIX}calendar": "calendar.full",
}
# Keys that make a write reach other people or other systems. `extendedProperties` is the
# adapter's own space and is not searched.
_DENIED_KEYS = frozenset(
    {
        "attendees", "attendeesomitted", "sendupdates", "sendnotifications",
        "guestscaninviteothers", "guestscanmodify", "guestscanseeotherguests",
        "anyonecanaddself", "conferencedata", "organizer", "creator",
    }
)  # fmt: skip


class GCalError(Exception):
    """A request failed. `status` is the HTTP status (None if no answer came), `reason` Google's
    own reason string where it gave one."""

    def __init__(
        self, status: int | None, reason: str, message: str, retry_after: int | None = None
    ) -> None:
        super().__init__(f"{status or 'no answer'} {reason}: {message}")
        self.status, self.reason, self.message, self.retry_after = (
            status,
            reason,
            message,
            retry_after,
        )


class GCalRefused(ValueError):
    """The connector would not send this request. Nothing was sent."""


@dataclass(frozen=True)
class GCalResponse:
    status: int
    headers: Mapping[str, str]
    body: bytes


class GCalTransport(Protocol):
    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> GCalResponse: ...


# -- decisions (module-level so a detector switch can replace each) -------------------------


def scopes_from_oauth(scopes: Iterable[str]) -> list[str]:
    """Token scopes in the profile's vocabulary. A scope with no name here keeps its own, so a
    token wider than the profile allows is seen as wider."""
    return [_SCOPE_NAMES.get(s, s) for s in scopes]


def event_problem(event: Mapping[str, Any]) -> str | None:
    """Why this event body must not be sent, or None."""
    for key, value in event.items():
        if str(key).lower() in _DENIED_KEYS:
            return f"the event carries {key!r}: no attendee, invitation or conference field is sent"
        if key == "extendedProperties":
            continue
        if isinstance(value, Mapping):
            nested = event_problem(value)
            if nested:
                return nested
    return None


def write_query() -> dict[str, str]:
    """Every write asks Google to notify nobody."""
    return {"sendUpdates": "none"}


def response_problem(response: GCalResponse) -> str | None:
    if 200 <= response.status < 300:
        return None
    return f"HTTP {response.status}"


def _error_parts(response: GCalResponse) -> tuple[str, str]:
    try:
        body = json.loads(response.body.decode("utf-8"))
        err = body["error"]
        reason = (err.get("errors") or [{}])[0].get("reason") or str(err.get("status") or "error")
        return str(reason), str(err.get("message") or "")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return "error", response.body[:200].decode("utf-8", "replace")


def _retry_after(response: GCalResponse) -> int | None:
    for key, value in response.headers.items():
        if key.lower() == "retry-after":
            try:
                return int(value)
            except ValueError:
                return None
    return None


class GoogleCalendarConnector:
    """Reads and the three writes against Google Calendar, with one OAuth token."""

    def __init__(
        self,
        transport: GCalTransport,
        *,
        access_token: str,
        oauth_scopes: Sequence[str],
        calendar_ids: Sequence[str] = ("primary",),
        base_url: str = BASE_URL,
        max_results: int = 250,
    ) -> None:
        self._transport = transport
        self._token = access_token
        self._oauth_scopes = tuple(oauth_scopes)
        self._calendar_ids = tuple(calendar_ids)
        self._base = base_url.rstrip("/")
        self._max = max_results

    # -- the manifest and the token  ---

    def list_operations(self) -> list[str]:
        return list(GCAL_OPERATIONS)

    def token_scopes(self) -> list[str]:
        return scopes_from_oauth(self._oauth_scopes)

    # -- requests ---

    def _call(
        self,
        method: str,
        path: str,
        query: Mapping[str, str] | None = None,
        body: Mapping[str, Any] | None = None,
        *,
        missing_ok: bool = False,
    ) -> dict[str, Any] | None:
        url = self._base + path + (f"?{urlencode(query, quote_via=quote)}" if query else "")
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        data: bytes | None = None
        if body is not None:
            headers["Content-Type"] = "application/json; charset=UTF-8"
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        try:
            response = self._transport.send(method, url, headers, data)
        except GCalError:
            raise
        except Exception as exc:
            raise GCalError(None, "transport", f"{type(exc).__name__}: {exc}") from exc
        if missing_ok and response.status in (404, 410):
            return None
        problem = response_problem(response)
        if problem:
            reason, message = _error_parts(response)
            raise GCalError(response.status, reason, message or problem, _retry_after(response))
        if response.status == 204 or not response.body:
            return {}
        try:
            parsed = json.loads(response.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise GCalError(response.status, "badResponse", "the response is not JSON") from exc
        if not isinstance(parsed, dict):
            raise GCalError(response.status, "badResponse", "the response is not a JSON object")
        return parsed

    @staticmethod
    def _events(calendar_id: str) -> str:
        return f"/calendar/v3/calendars/{quote(calendar_id, safe='')}/events"

    def _list(
        self, calendar_id: str, query: dict[str, str], page_token: str | None
    ) -> dict[str, Any]:
        if page_token:
            query = {**query, "pageToken": page_token}
        found = self._call("GET", self._events(calendar_id), query)
        assert found is not None
        return found

    # -- reads ---

    def list_calendars(self) -> dict[str, Any]:
        found = self._call("GET", "/calendar/v3/users/me/calendarList")
        assert found is not None
        return found

    def list_events(
        self, *, calendar_id: str, start: str, end: str, page_token: str | None = None
    ) -> dict[str, Any]:
        return self._list(calendar_id, self._window(start, end), page_token)

    def search_events(
        self, *, calendar_id: str, query: str, start: str, end: str, page_token: str | None = None
    ) -> dict[str, Any]:
        return self._list(calendar_id, {**self._window(start, end), "q": query}, page_token)

    def _window(self, start: str, end: str) -> dict[str, str]:
        return {
            "timeMin": start,
            "timeMax": end,
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": str(self._max),
        }

    def get_event(self, *, calendar_id: str, event_id: str) -> dict[str, Any] | None:
        return self._call(
            "GET", f"{self._events(calendar_id)}/{quote(event_id, safe='')}", missing_ok=True
        )

    def list_changes(self, *, since: str) -> list[dict[str, str]]:
        """What changed since `since`, on each calendar this connector was given: for the
        gate's reconciliation. A cancelled event is `deleted`; one created since is `created`."""
        cutoff = datetime.fromisoformat(since)
        rows: list[dict[str, str]] = []
        for calendar_id in self._calendar_ids:
            token: str | None = None
            while True:
                page = self._list(
                    calendar_id,
                    {
                        "updatedMin": since,
                        "showDeleted": "true",
                        "singleEvents": "true",
                        "maxResults": str(self._max),
                    },
                    token,
                )
                for event in page.get("items") or []:
                    rows.append(
                        {
                            "calendar_id": calendar_id,
                            "event_id": str(event["id"]),
                            "change": _classify(event, cutoff),
                        }
                    )
                token = page.get("nextPageToken") or None
                if not token:
                    break
        return rows

    # -- the three writes (each needs a plan token from the gate) ---

    def create_event(self, *, calendar_id: str, event: Mapping[str, Any]) -> dict[str, Any]:
        self._guard(event)
        made = self._call("POST", self._events(calendar_id), write_query(), event)
        assert made is not None
        return made

    def update_event(
        self, *, calendar_id: str, event_id: str, event: Mapping[str, Any]
    ) -> dict[str, Any]:
        """`events.patch`: only the fields given change."""
        self._guard(event)
        made = self._call(
            "PATCH", f"{self._events(calendar_id)}/{quote(event_id, safe='')}", write_query(), event
        )
        assert made is not None
        return made

    def delete_event(self, *, calendar_id: str, event_id: str) -> dict[str, Any]:
        self._call(
            "DELETE", f"{self._events(calendar_id)}/{quote(event_id, safe='')}", write_query()
        )
        return {"id": event_id}

    @staticmethod
    def _guard(event: Mapping[str, Any]) -> None:
        problem = event_problem(event)
        if problem:
            raise GCalRefused(problem)


def _classify(event: Mapping[str, Any], cutoff: datetime) -> str:
    if event.get("status") == "cancelled":
        return "deleted"
    created = event.get("created")
    try:
        if created and datetime.fromisoformat(str(created)) >= cutoff:
            return "created"
    except ValueError:
        pass
    return "updated"
