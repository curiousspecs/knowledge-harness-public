"""Dated revisits (KH-31). A decision's `revisit_on` date is raised from that day; a free-text
`revisit_if` with no date is listed for review and never raised by date."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from knowledgeharness.projects.project import Project


@dataclass(frozen=True)
class Revisit:
    decision_id: str
    revisit_if: str
    revisit_on: date | None
    state: str  # RAISED, PENDING, FOR-REVIEW
    note: str = ""


def _is_due(on: date, today: date) -> bool:
    return today >= on


def check_revisits(project: Project, today: date) -> list[Revisit]:
    out: list[Revisit] = []
    for item in project.items_of("decision"):
        condition = str(item.fields.get("revisit_if") or "")
        text = str(item.fields.get("revisit_on") or "").strip()
        if not condition and not text:
            continue
        if not text:
            out.append(
                Revisit(item.id, condition, None, "FOR-REVIEW", "free-text condition, no date")
            )
            continue
        try:
            on = date.fromisoformat(text)
        except ValueError:
            out.append(
                Revisit(item.id, condition, None, "FOR-REVIEW", f"not machine-checkable: {text}")
            )
            continue
        state = "RAISED" if _is_due(on, today) else "PENDING"
        out.append(Revisit(item.id, condition, on, state, f"revisit on {on.isoformat()}"))
    return out
