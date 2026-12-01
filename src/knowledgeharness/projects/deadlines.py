"""Deadlines against the calendar (KH-29).

An obligation with a `due` date carries a source document. The check reads the calendar in the
same run, and reports a deadline that is in no event, an event link that does not exist or sits on
another day, and a source document that is not there. With the calendar unreadable it reports "not
checked" and no findings: it never calls an unread calendar clean.

An event with no link counts as the deadline's own only if it is on the day and its summary shares
two words of three letters or more with the obligation's title; any event on the day would
otherwise hide a missing one.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from knowledgeharness.projects.harvest import on_disk
from knowledgeharness.projects.project import Project

_STOP = {"the", "and", "for", "send", "due", "with", "from", "that", "this"}


class CalendarUnreadable(RuntimeError):
    """The calendar could not be read; the cause is in the message."""


@dataclass(frozen=True)
class CalEvent:
    id: str
    summary: str
    start: str  # a date, or a date and time with an offset
    end: str


@dataclass(frozen=True)
class DeadlineFinding:
    obligation_id: str
    kind: str  # NOT-ON-CALENDAR, LINK-BROKEN, LINK-MISMATCH, SOURCE-MISSING, NO-SOURCE
    due: str
    source: str
    detail: str

    def describe(self) -> str:
        return f"{self.obligation_id} {self.kind}: {self.detail}"


@dataclass(frozen=True)
class DeadlineCheck:
    findings: list[DeadlineFinding] = field(default_factory=list)
    checked: int = 0
    not_checked: str | None = None


def load_calendar_export(path: Path) -> list[CalEvent]:
    """Events from a calendar export (`{"events": [{"id", "summary", "start", "end"}]}`)."""
    path = Path(path)
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
        events = [
            CalEvent(
                str(e["id"]),
                str(e.get("summary") or ""),
                str(e["start"]),
                str(e.get("end") or e["start"]),
            )
            for e in raw["events"]
        ]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise CalendarUnreadable(f"{path}: cannot read the calendar export ({exc})") from exc
    return events


def event_covers(event: CalEvent, day: str) -> bool:
    """Whether the event is on `day` (YYYY-MM-DD), in the event's own zone. An all-day event's
    end is exclusive; a timed event's end day is included."""
    start, end = event.start[:10], event.end[:10]
    if len(event.start) == 10:
        if end > start:
            return start <= day < end
        return day == start
    return start <= day <= max(start, end)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", text.casefold()) if w not in _STOP}


def _same_deadline(event: CalEvent, title: str) -> bool:
    return len(_words(title) & _words(event.summary)) >= 2


def _on_calendar(events: list[CalEvent], due: str, title: str) -> bool:
    return any(event_covers(e, due) and _same_deadline(e, title) for e in events)


def _valid_day(text: str) -> bool:
    try:
        date.fromisoformat(text)
    except ValueError:
        return False
    return True


def check_deadlines(project: Project, calendar: Callable[[], list[CalEvent]]) -> DeadlineCheck:
    try:
        events = calendar()
    except CalendarUnreadable as exc:
        return DeadlineCheck(not_checked=str(exc))
    by_id = {e.id: e for e in events}
    findings: list[DeadlineFinding] = []
    checked = 0
    for item in project.items_of("obligation"):
        due = str(item.fields.get("due") or "")
        if not due:
            continue
        checked += 1
        oid = item.id
        title = str(item.fields.get("title") or "")
        source = str(item.fields.get("source") or "")
        if not _valid_day(due):
            findings.append(
                DeadlineFinding(oid, "NOT-ON-CALENDAR", due, source, f"due {due!r} is not a date")
            )
            continue
        if not source:
            findings.append(
                DeadlineFinding(
                    oid, "NO-SOURCE", due, source, f"due {due} names no source document"
                )
            )
        elif not on_disk(project.root, source):
            findings.append(
                DeadlineFinding(
                    oid, "SOURCE-MISSING", due, source, f"source {source} is not on disk"
                )
            )
        link = str(item.fields.get("cal_event") or "")
        if link:
            event = by_id.get(link)
            if event is None:
                findings.append(
                    DeadlineFinding(
                        oid,
                        "LINK-BROKEN",
                        due,
                        source,
                        f"linked event {link} is not on the calendar",
                    )
                )
            elif not event_covers(event, due):
                findings.append(
                    DeadlineFinding(
                        oid,
                        "LINK-MISMATCH",
                        due,
                        source,
                        f"linked event {link} is on {event.start[:10]}, the deadline is {due}",
                    )
                )
            continue
        if not _on_calendar(events, due, title):
            where = f", source {source}" if source else ""
            findings.append(
                DeadlineFinding(
                    oid, "NOT-ON-CALENDAR", due, source, f"due {due} is in no calendar event{where}"
                )
            )
    return DeadlineCheck(findings, checked, None)
