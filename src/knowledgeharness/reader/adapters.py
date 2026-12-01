"""Source adapters for the reader. Fixtures and the stubs use these; the live calendar, to-do
and memory adapters (increments T and M) implement the same `SourceAdapter` protocol.

`CalendarListAdapter` reads through a connector's `list_events`; `FileExportAdapter` reads a
JSON export (a list, or an object with `items`) of to-dos, events or wiki pages.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from knowledgeharness.reader.items import AdapterRead, RawItem, Window

_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def clean_title(text: object) -> str:
    return _CONTROL.sub(" ", str(text)).strip()


def _when(value: str) -> datetime:
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


class CalendarListAdapter:
    item_kind = "event"
    route = "direct-readonly"
    adapter = "calendar-list"
    adapter_version = "0.1"

    def __init__(
        self, connector: Any, calendar_id: str, *, body_cap: int = 100_000, max_pages: int = 3
    ) -> None:
        self.connector, self.calendar_id = connector, calendar_id
        self.body_cap, self.max_pages = body_cap, max_pages
        self.source = f"gcal:{calendar_id}"

    def read(self, window: Window) -> AdapterRead:
        items: list[RawItem] = []
        token: str | None = None
        expected: int | None = None
        metadata_only = False
        pages = 0
        for _ in range(self.max_pages):
            response = self.connector.list_events(
                calendar_id=self.calendar_id,
                start=window.start.isoformat(),
                end=window.end.isoformat(),
                page_token=token,
            )
            pages += 1
            if not isinstance(response, Mapping):
                raise ValueError(f"unexpected {type(response).__name__} response from list_events")
            if "items" not in response:
                metadata_only = True
                token = None
                break
            items += [self._map(e) for e in response["items"]]
            if response.get("totalItems") is not None:
                expected = int(response["totalItems"])
            token = response.get("nextPageToken") or None
            if not token:
                break
        return AdapterRead(items, token, expected, metadata_only, pages)

    def _map(self, event: Mapping[str, Any]) -> RawItem:
        start, end = event.get("start") or {}, event.get("end") or {}
        organizer = event.get("organizer")
        description = str(event.get("description") or "")
        return RawItem(
            source_id=str(event["id"]),
            title=clean_title(event.get("summary") or "(no title)"),
            body=description[: self.body_cap] if description else None,
            truncated=len(description) > self.body_cap,
            fields={
                "start": start.get("dateTime") or start.get("date"),
                "end": end.get("dateTime") or end.get("date"),
                "all_day": "date" in start and "dateTime" not in start,
                "tz": start.get("timeZone"),
                "attendee_count": len(event.get("attendees") or []),
                "organiser_is_owner": organizer.get("self") is True
                if isinstance(organizer, Mapping)
                else None,
            },
        )


class FileExportAdapter:
    route = "file-export"
    adapter = "file-export"
    adapter_version = "0.1"

    def __init__(self, source: str, item_kind: str, path: Path) -> None:
        if item_kind not in ("todo", "page", "event"):
            raise ValueError(f"unsupported export kind: {item_kind}")
        self.source, self.item_kind, self.path = source, item_kind, Path(path)

    def read(self, window: Window) -> AdapterRead:
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        rows = raw["items"] if isinstance(raw, dict) else raw
        if not isinstance(rows, list):
            raise ValueError("export is not a list of items")
        items = [self._map(r) for r in rows]
        if self.item_kind == "event":
            items = [i for i in items if self._in_window(i, window)]
        return AdapterRead(items)

    @staticmethod
    def _in_window(item: RawItem, window: Window) -> bool:
        start = item.fields.get("start")
        return bool(start) and window.start <= _when(str(start)) < window.end

    def _map(self, row: Mapping[str, Any]) -> RawItem:
        title = clean_title(row.get("title") or row.get("text") or row.get("summary") or "")
        body = row.get("body")
        fields: dict[str, Any] = {}
        if self.item_kind == "todo":
            fields = {k: row.get(k) for k in ("due", "status", "src", "cal", "checked", "evidence")}
        elif self.item_kind == "event":
            fields = {"start": row.get("start"), "end": row.get("end")}
        return RawItem(
            str(row["id"]), title, str(body) if body is not None else None, False, fields
        )
