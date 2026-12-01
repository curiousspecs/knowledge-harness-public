"""Recurring obligations (KH-30): a rule is expanded into dated occurrences, and an occurrence
that fell due with no record is reported with its date.

Rules the harness can expand: `weekly on <Weekday>`, `every <Weekday>`, `every week on <Weekday>`
and the fortnightly forms `fortnightly on <Weekday>`, `every second <Weekday>`,
`every other <Weekday>`. Any other text is refused; a rule is never silently ignored. An occurrence
is accounted for when the item records it as `done` or `skipped`; today's occurrence is due, not
missed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from knowledgeharness.projects.items import Item

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
ACCOUNTED = ("done", "skipped")
_DAY = "(" + "|".join(WEEKDAYS) + ")"
_RULES = (
    (re.compile(rf"^weekly on {_DAY}$", re.I), 7),
    (re.compile(rf"^every week on {_DAY}$", re.I), 7),
    (re.compile(rf"^every {_DAY}$", re.I), 7),
    (re.compile(rf"^fortnightly on {_DAY}$", re.I), 14),
    (re.compile(rf"^every second {_DAY}$", re.I), 14),
    (re.compile(rf"^every other {_DAY}$", re.I), 14),
)


class RecurrenceError(ValueError):
    """The recurrence text is not a rule the harness can expand."""


@dataclass(frozen=True)
class Rule:
    step_days: int
    weekday: int  # Monday is 0

    @property
    def weekday_name(self) -> str:
        return WEEKDAYS[self.weekday]


def parse_rule(text: str | None) -> Rule | None:
    """None for no recurrence; a Rule; or RecurrenceError."""
    cleaned = " ".join((text or "").split())
    if cleaned.casefold() in ("", "none"):
        return None
    for pattern, step in _RULES:
        m = pattern.match(cleaned)
        if m:
            return Rule(step, [d.casefold() for d in WEEKDAYS].index(m.group(1).casefold()))
    raise RecurrenceError(f"cannot expand the recurrence {text!r}")


def expected_dates(rule: Rule, start: date, end: date) -> list[date]:
    out: list[date] = []
    current = start
    while current <= end:
        out.append(current)
        current += timedelta(days=rule.step_days)
    return out


def _missing_dates(expected: list[date], recorded: dict[date, str], today: date) -> list[date]:
    return [d for d in expected if d < today and recorded.get(d) not in ACCOUNTED]


@dataclass(frozen=True)
class Series:
    item_id: str
    title: str
    rule_text: str
    expected: list[date] = field(default_factory=list)
    missed: list[date] = field(default_factory=list)
    due_today: list[date] = field(default_factory=list)
    next_due: date | None = None
    problems: list[str] = field(default_factory=list)


def _date(text: object) -> date | None:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        return None


def check_series(item: Item, today: date) -> Series | None:
    """The series an obligation item declares, or None when it recurs on no rule."""
    text = str(item.fields.get("recurrence") or "")
    title = str(item.fields.get("title") or "")
    try:
        rule = parse_rule(text)
    except RecurrenceError as exc:
        return Series(item.id, title, text, problems=[str(exc)])
    if rule is None:
        return None
    start = _date(item.fields.get("start"))
    if start is None:
        return Series(item.id, title, text, problems=["a recurring obligation needs a start date"])
    problems: list[str] = []
    if start.weekday() != rule.weekday:
        problems.append(
            f"start {start.isoformat()} is a {WEEKDAYS[start.weekday()]}, "
            f"the rule says {rule.weekday_name}"
        )
    recorded: dict[date, str] = {}
    raw = item.fields.get("occurrences")
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        when = _date(entry.get("date"))
        if when is None:
            problems.append(f"occurrence with an unreadable date {entry.get('date')!r}")
        else:
            recorded[when] = str(entry.get("state") or "")
    expected = expected_dates(rule, start, today)
    series = set(expected_dates(rule, start, today + timedelta(days=rule.step_days)))
    for when in sorted(recorded):
        if when not in series and when <= today:
            problems.append(f"occurrence {when.isoformat()} is not on the rule's series")
    missed = _missing_dates(expected, recorded, today)
    upcoming = expected_dates(rule, start, today + timedelta(days=rule.step_days))
    next_due = next((d for d in upcoming if d >= today and recorded.get(d) not in ACCOUNTED), None)
    due_today = [d for d in expected if d == today and recorded.get(d) not in ACCOUNTED]
    return Series(item.id, title, text, expected, missed, due_today, next_due, problems)
