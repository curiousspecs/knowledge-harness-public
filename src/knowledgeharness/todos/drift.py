"""Task-to-event drift and event conflicts (KH-24).

`check_drift` reads the calendar itself, through the Unified Reader, every time it runs: it takes
no list of events. With the calendar unread (an exception, a canary not seen, a metadata-only
answer, a page left, no canary configured) it reports "not checked" with the cause and no
findings, because a calendar that was not read must never look clean.

Findings: CAL-DATE (an open task's due date is not on its event's day), CAL-MISSING (the linked
event is not in what was read and, if a lookup was given, is not there either) and CAL-OVERLAP
(two timed events overlap). Events no task links to are listed, not reported as drift.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from knowledgeharness.projects.deadlines import CalEvent, event_covers
from knowledgeharness.reader.items import ReaderItem, Receipt, Window
from knowledgeharness.reader.reader import UnifiedReader
from knowledgeharness.todos.grammar import Task, valid_date

Lookup = Callable[[str], Mapping[str, Any] | None]


@dataclass(frozen=True)
class DriftFinding:
    kind: str
    task_id: str | None
    event_id: str
    detail: str
    other_event_id: str = ""

    def describe(self) -> str:
        who = f"{self.task_id} " if self.task_id else ""
        return f"{self.kind} {who}{self.event_id}: {self.detail}"


@dataclass
class DriftReport:
    findings: list[DriftFinding] = field(default_factory=list)
    checked: int = 0
    not_checked: str | None = None
    unlinked_events: list[str] = field(default_factory=list)

    def describe(self) -> str:
        if self.not_checked is not None:
            return f"not checked: {self.not_checked}"
        lines = [f.describe() for f in self.findings]
        lines.append(f"{self.checked} linked task(s) checked against the calendar")
        if self.unlinked_events:
            lines.append("events no task links to: " + ", ".join(self.unlinked_events))
        return "\n".join(lines)


def unread_cause(receipt: Receipt) -> str | None:
    """Why the calendar cannot be compared against, or None when it was fully read."""
    if receipt.unread:
        return f"{receipt.outcome}: {receipt.cause}"
    return None


def _event(item: ReaderItem) -> CalEvent:
    start = str(item.start or "")
    return CalEvent(item.source_id, item.title, start, str(item.end or start))


def date_drift(task: Task, event: CalEvent) -> DriftFinding | None:
    """The task is due on a day the event is not on."""
    if task.due and not event_covers(event, task.due):
        return DriftFinding(
            "CAL-DATE",
            task.id,
            event.id,
            f"{task.id} is due {task.due} but its event {event.id} is on {event.start[:10]}",
        )
    return None


def _timed(event: CalEvent) -> tuple[datetime, datetime] | None:
    if len(event.start) <= 10 or len(event.end) <= 10 or event.end == event.start:
        return None
    try:
        a, b = datetime.fromisoformat(event.start), datetime.fromisoformat(event.end)
    except ValueError:
        return None
    if a.tzinfo is None or b.tzinfo is None:
        return None
    return (a, b) if b > a else None


def overlaps(events: Sequence[CalEvent]) -> list[DriftFinding]:
    """Pairs of timed events that overlap. Touching is not overlapping; all-day events are
    not timed and are left out."""
    timed = sorted(
        ((e, span) for e in events if (span := _timed(e)) is not None), key=lambda p: p[1][0]
    )
    out: list[DriftFinding] = []
    for i, (a, (a0, a1)) in enumerate(timed):
        for b, (b0, b1) in timed[i + 1 :]:
            if b0 >= a1:
                break
            if a0 < b1 and b0 < a1:
                out.append(
                    DriftFinding(
                        "CAL-OVERLAP",
                        None,
                        a.id,
                        f"{a.id} ({a.summary!r}) and {b.id} ({b.summary!r}) overlap",
                        b.id,
                    )
                )
    return out


def check_drift(
    tasks: Sequence[Task],
    reader: UnifiedReader,
    source: str,
    window: Window,
    *,
    lookup: Lookup | None = None,
) -> DriftReport:
    result = reader.read(window, [source])
    receipt = result.receipts[0]
    cause = unread_cause(receipt)
    if cause is not None:
        return DriftReport(not_checked=cause)
    events = {i.source_id: _event(i) for i in result.items}
    findings: list[DriftFinding] = []
    checked = 0
    for task in tasks:
        link = task.field("cal")
        if not (link and task.is_open and task.due and valid_date(task.due)):
            continue
        checked += 1
        event = events.get(link)
        if event is None:
            event, why = _look_up(link, lookup)
            if event is None:
                findings.append(DriftFinding("CAL-MISSING", task.id, link, f"{task.id}: {why}"))
                continue
        drift = date_drift(task, event)
        if drift:
            findings.append(drift)
    findings += overlaps(list(events.values()))
    linked = {t.field("cal") for t in tasks if t.field("cal")}
    unlinked = sorted(eid for eid in events if eid not in linked)
    return DriftReport(findings, checked, None, unlinked)


def _look_up(link: str, lookup: Lookup | None) -> tuple[CalEvent | None, str]:
    if lookup is None:
        return None, f"event {link} is not in the window read"
    try:
        found = lookup(link)
    except Exception as exc:
        return None, f"event {link} is not in the window read and could not be looked up ({exc})"
    if found is None:
        return None, f"event {link} is gone (not in the window read, and a lookup found nothing)"
    start_value = found.get("start")
    end_value = found.get("end", start_value)
    start = _when(start_value)
    return CalEvent(link, str(found.get("summary") or ""), start, _when(end_value) or start), ""


def _when(value: Any) -> str:
    if isinstance(value, Mapping):
        return str(value.get("dateTime") or value.get("date") or "")
    return str(value or "")
