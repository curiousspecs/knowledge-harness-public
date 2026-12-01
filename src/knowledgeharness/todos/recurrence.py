"""Recurring tasks (KH-30). A rule on a task (`🔁 weekly on Monday`) makes it the head of a series;
each later occurrence is its own task with the source `recur:<head id>:<date>`.

Closing an occurrence creates the next one (the first date on the rule that is after the closed
due date and not before today). A date on the rule, before today, that no task in the series
carries is a skipped occurrence and is reported with its date; today's occurrence is due, not
missed. The rule grammar is the one the project module already expands.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, timedelta

from knowledgeharness.projects.recurrence import RecurrenceError, Rule, expected_dates, parse_rule
from knowledgeharness.todos.grammar import Task, valid_date
from knowledgeharness.todos.sweep import SweepFinding

SKIPPED = "SKIPPED-OCCURRENCE"


def head_of(task: Task) -> str | None:
    """The id of the series this task belongs to, or None when it recurs on no rule."""
    if task.recur is None:
        return None
    src = task.field("src") or ""
    if src.startswith("recur:"):
        parts = src.split(":")
        if len(parts) >= 3:
            return parts[1]
    return task.id


def occurrence_src(head: str, when: date) -> str:
    return f"recur:{head}:{when.isoformat()}"


def rule_of(task: Task) -> Rule | None:
    try:
        return parse_rule(task.recur)
    except RecurrenceError:
        return None


def series(tasks: Sequence[Task]) -> dict[str, list[Task]]:
    out: dict[str, list[Task]] = {}
    for t in tasks:
        head = head_of(t)
        if head:
            out.setdefault(head, []).append(t)
    return out


def next_date(rule: Rule, anchor: date, after: date, today: date) -> date:
    """The first date on the rule, counted from `anchor`, that is after `after` and not before
    `today`."""
    start = max(after + timedelta(days=1), today)
    for d in expected_dates(rule, anchor, start + timedelta(days=rule.step_days * 2)):
        if d >= start:
            return d
    raise AssertionError("a rule always has a next date")  # pragma: no cover


def anchor_of(members: Sequence[Task]) -> date | None:
    dues = [date.fromisoformat(t.due) for t in members if t.due and valid_date(t.due)]
    return min(dues) if dues else None


def skipped_dates(tasks: Sequence[Task], today: date) -> list[SweepFinding]:
    """Dates on a series' rule, before today, with no task in the series."""
    out: list[SweepFinding] = []
    for head, members in sorted(series(tasks).items()):
        rule = rule_of(members[0])
        anchor = anchor_of(members)
        if rule is None or anchor is None:
            continue
        have = {t.due for t in members}
        for d in expected_dates(rule, anchor, today):
            if d < today and d.isoformat() not in have:
                out.append(
                    SweepFinding(
                        SKIPPED,
                        (head,),
                        f"{head}: no task for the occurrence due {d.isoformat()} "
                        f"({members[0].recur})",
                        {"date": d.isoformat(), "origin": head, "rule": members[0].recur or ""},
                    )
                )
    return out
