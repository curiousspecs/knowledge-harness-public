"""Task-to-event links (KH-24, KH-63). A task is mirrored as an all-day event on its due date;
the event is created only through the Write Gate, and the task gets its `@cal` link only if the
event read back as written."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from knowledgeharness.gate import Caller, WriteGate
from knowledgeharness.todos.grammar import Task, valid_date
from knowledgeharness.todos.store import TodoStore


class LinkRefused(Exception):
    """The task is not mirrored; the message says why. Nothing was written."""


def event_for_task(task: Task) -> dict[str, Any]:
    if task.is_gate:
        raise LinkRefused(f"{task.id} is a gate, and a gate is not mirrored")
    if task.is_closed:
        raise LinkRefused(f"{task.id} is closed")
    if not task.due or not valid_date(task.due):
        raise LinkRefused(f"{task.id} has no due date")
    day = date.fromisoformat(task.due)
    return {
        "summary": task.action,
        "start": {"date": day.isoformat()},
        "end": {"date": (day + timedelta(days=1)).isoformat()},
        "description": f"Task {task.id}",
        "extendedProperties": {"private": {"harness_task": task.id}},
    }


def mirror_task_to_event(
    gate: WriteGate,
    store: TodoStore,
    task_id: str,
    *,
    calendar_id: str,
    caller: Caller,
    approval: str,
) -> str:
    """Create the task's event through the gate and record the link. Returns the event id."""
    task = store.task(task_id)
    if task.field("cal"):
        raise LinkRefused(f"{task_id} is already linked to event {task.field('cal')}")
    body = event_for_task(task)
    outcome = gate.execute(
        "cal.create_event",
        {"calendar_id": calendar_id, "event": body},
        approval=approval,
        caller=caller,
        evidence=f"task {task_id}",
    )
    if outcome.readback is not True or not outcome.provider_ref:
        raise LinkRefused(
            f"the event for {task_id} did not read back as written (attempt {outcome.wa_id}); "
            "no link was made"
        )
    store.revise(task_id, fields={"cal": outcome.provider_ref})
    return outcome.provider_ref
