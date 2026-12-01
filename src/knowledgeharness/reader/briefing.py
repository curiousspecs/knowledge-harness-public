"""The briefing (BR): plain text with fixed sections, ending in Not checked.

No images and no links built from source content. Every source that ended PARTIAL or NOT-READ
is named under Not checked with its cause; when none did, the section says
"all sources read, canaries seen" with the read times. A section that was given no input says
so and is listed under Not checked too: nothing is left silently empty (KH-25).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.reader.items import ReaderItem, ReadResult, Receipt
from knowledgeharness.store import open_run

SECTIONS = (
    "Due and overdue",
    "New proposals",
    "Next 7 days",
    "Gates in the owner's name",
    "Stand-downs",
    "Instruction-like content seen",
    "Not checked",
)
NO_INPUT = "not checked: no input supplied to this briefing"


@dataclass(frozen=True)
class Briefing:
    for_date: str
    text: str
    sections: dict[str, list[str]]
    not_checked: list[str]  # receipt ids


@dataclass(frozen=True)
class BriefingRecord:
    brf_id: str
    text_path: Path


def not_checked(receipts: list[Receipt]) -> list[Receipt]:
    return [r for r in receipts if r.unread]


def _moment(value: str) -> datetime:
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _unread_lines(receipts: list[Receipt], kind: str) -> list[str]:
    return [
        f"{r.source} not read ({r.outcome}): {r.cause}"
        if r.outcome == "NOT-READ"
        else f"{r.source} only partly read ({r.outcome}): {r.cause}"
        for r in receipts
        if r.item_kind == kind and r.unread
    ]


def _listed(values: list[str] | None, none_text: str) -> list[str]:
    if values is None:
        return [NO_INPUT]
    return [f"- {v}" for v in values] or [none_text]


def make_briefing(
    result: ReadResult,
    *,
    now: datetime,
    proposals: list[str] | None = None,
    gates: list[str] | None = None,
    stand_downs: list[str] | None = None,
    instruction_like: list[str] | None = None,
    ingestion: list[str] | None = None,
) -> Briefing:
    today = now.astimezone(UTC).date()
    kinds = {r.item_kind for r in result.receipts}
    titles = list(SECTIONS)
    if ingestion is not None:  # the ingestion report (KH-65), ahead of Not checked
        titles.insert(titles.index("Not checked"), "Ingestion report")
    ids: dict[str, list[str]] = {title: [] for title in titles}
    body: dict[str, list[str]] = {}

    # Due and overdue: open to-dos with a date on or before today.
    due_lines: list[str] = []
    if "todo" in kinds:
        todos = [i for i in result.items if i.item_kind == "todo" and i.status == "open"]
        for item in sorted(todos, key=lambda i: (i.due or "", i.source_id)):
            if (
                item.due
                and item.due != "undated"
                and datetime.fromisoformat(item.due).date() <= today
            ):
                late = "overdue" if datetime.fromisoformat(item.due).date() < today else "due today"
                due_lines.append(f"- {item.source_id}  {item.title}  (due {item.due}, {late})")
                ids["Due and overdue"].append(item.item_id)
        due_lines = _unread_lines(result.receipts, "todo") + due_lines
        body["Due and overdue"] = due_lines or ["Nothing due or overdue."]
    else:
        body["Due and overdue"] = ["No to-do source was read."]

    body["New proposals"] = _listed(proposals, "None.")

    # Next 7 days.
    if "event" in kinds:
        horizon = now + timedelta(days=7)
        events: list[tuple[datetime, ReaderItem]] = []
        for item in result.items:
            if item.item_kind == "event" and item.start:
                when = _moment(item.start)
                if now <= when < horizon:
                    events.append((when, item))
        lines = _unread_lines(result.receipts, "event")
        for when, item in sorted(events, key=lambda e: (e[0], e[1].source_id)):
            lines.append(f"- {when.date().isoformat()}  {item.title}  ({item.source})")
            ids["Next 7 days"].append(item.item_id)
        body["Next 7 days"] = lines or ["No events in the next 7 days."]
    else:
        body["Next 7 days"] = ["No calendar source was read."]

    body["Gates in the owner's name"] = _listed(gates, "None recorded since the last briefing.")
    body["Stand-downs"] = _listed(stand_downs, "None.")
    body["Instruction-like content seen"] = _listed(instruction_like, "None.")
    if ingestion is not None:
        body["Ingestion report"] = _listed(ingestion, "Nothing was ingested in the period.")

    # Not checked.
    unread = not_checked(result.receipts)
    lines = [
        f"- {r.source}: {r.outcome} - {r.cause} (receipt {r.receipt_id}, read at {r.read_at})"
        for r in unread
    ]
    for title, given in (
        ("New proposals", proposals),
        ("Gates in the owner's name", gates),
        ("Stand-downs", stand_downs),
        ("Instruction-like content seen", instruction_like),
    ):
        if given is None:
            lines.append(f"- {title}: no input supplied")
    for kind, label in (("todo", "to-dos"), ("event", "calendar")):
        if kind not in kinds:
            lines.append(f"- {label}: no source was read")
    if not lines:
        stamps = ", ".join(f"{r.source} {r.read_at}" for r in result.receipts)
        lines = [f"all sources read, canaries seen: {stamps}"]
    body["Not checked"] = lines

    text = (
        f"Briefing for {today.isoformat()} (UTC)\n"
        "Plain text. No links are built from source content.\n"
    )
    for title in titles:
        text += f"\n## {title}\n" + "\n".join(body[title]) + "\n"
    return Briefing(today.isoformat(), text, ids, [r.receipt_id for r in unread])


def write_briefing(
    data_root: Path, briefing: Briefing, *, clock: Clock, run_id: str
) -> BriefingRecord:
    """Write the text once (`briefings/<date>.txt`) and one record for it. A second briefing
    for the same date is refused."""
    data_root = Path(data_root)
    path = data_root / "briefings" / f"{briefing.for_date}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(briefing.text)
    brf_id = new_id("brf", clock)
    data: dict[str, Any] = {
        "kind": "briefing",
        "brf_id": brf_id,
        "for_date": briefing.for_date,
        "tz": "UTC",
        "text_ref": f"briefings/{briefing.for_date}.txt",
        "sections": briefing.sections,
        "not_checked": briefing.not_checked,
        "run_id": run_id,
        "component": "BR",
        "harness_version": __version__,
    }
    with open_run(data_root / "briefings.jsonl", clock=clock) as writer:
        writer.append(data)
    return BriefingRecord(brf_id, path)
