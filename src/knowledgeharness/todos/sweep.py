"""The sweep: duplicates and overdue gates among a list's tasks (docs/21 section 3.17).

Each finder is a module-level function so the T-KH-44 check can switch it off. A sweep reads; the
follow-up an overdue gate needs is made by `TodoStore.reconcile`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from knowledgeharness.todos.grammar import (
    SHARED_SRC_KINDS,
    Task,
    valid_date,
    word_jaccard,
)

NEAR_DUPLICATE_THRESHOLD = 0.6
FOLLOWUP_DAYS = 2


@dataclass(frozen=True)
class SweepFinding:
    kind: str  # NEAR-DUPLICATE, DUPLICATE-SOURCE, DUPLICATE-CAL, OVERDUE-GATE, SKIPPED-OCCURRENCE
    task_ids: tuple[str, ...]
    detail: str
    data: Mapping[str, str] = field(default_factory=dict)

    def describe(self) -> str:
        return f"{self.kind} {', '.join(self.task_ids)}: {self.detail}"


def _open_tasks(tasks: Sequence[Task]) -> list[Task]:
    return [t for t in tasks if t.is_open and not t.is_gate]


def _depends(a: Task, b: Task) -> bool:
    return b.id in a.deps or a.id in b.deps


def _followup_pair(a: Task, b: Task) -> bool:
    return (a.field("src") == f"gate:{b.id}") or (b.field("src") == f"gate:{a.id}")


def near_duplicates(
    tasks: Sequence[Task], threshold: float = NEAR_DUPLICATE_THRESHOLD
) -> list[SweepFinding]:
    open_ = _open_tasks(tasks)
    out: list[SweepFinding] = []
    for i, a in enumerate(open_):
        for b in open_[i + 1 :]:
            if _depends(a, b) or _followup_pair(a, b):
                continue
            j = word_jaccard(a.action, b.action)
            if j >= threshold:
                out.append(
                    SweepFinding(
                        "NEAR-DUPLICATE",
                        (a.id, b.id),
                        f"{a.id} and {b.id} share {j:.0%} of their words",
                        {"jaccard": f"{j:.2f}"},
                    )
                )
    return out


def similar_open(
    action: str, tasks: Sequence[Task], threshold: float = NEAR_DUPLICATE_THRESHOLD
) -> list[Task]:
    """Open tasks whose action is too like `action`: what `add` refuses unless forced."""
    return [t for t in _open_tasks(tasks) if word_jaccard(action, t.action) >= threshold]


def duplicate_sources(
    tasks: Sequence[Task], shared: Iterable[str] = SHARED_SRC_KINDS
) -> list[SweepFinding]:
    kinds = set(shared)
    by_src: dict[str, list[Task]] = {}
    for t in _open_tasks(tasks):
        src = t.field("src")
        if src and src.partition(":")[0] not in kinds:
            by_src.setdefault(src, []).append(t)
    return [
        SweepFinding(
            "DUPLICATE-SOURCE",
            tuple(t.id for t in group),
            f"{len(group)} open tasks carry @src:{src}",
            {"src": src},
        )
        for src, group in sorted(by_src.items())
        if len(group) > 1
    ]


def duplicate_cals(tasks: Sequence[Task]) -> list[SweepFinding]:
    by_cal: dict[tuple[str, str], list[Task]] = {}
    for t in _open_tasks(tasks):
        cal = t.field("cal")
        if cal:
            by_cal.setdefault((cal, t.field("src") or ""), []).append(t)
    return [
        SweepFinding(
            "DUPLICATE-CAL",
            tuple(t.id for t in group),
            f"{len(group)} open tasks mirror event {cal}",
            {"cal": cal},
        )
        for (cal, _src), group in sorted(by_cal.items())
        if len(group) > 1
    ]


def overdue_gates(tasks: Sequence[Task], today: date) -> list[SweepFinding]:
    """Third-party gates past their follow-up date that no follow-up task covers."""
    covered = {(t.field("src") or "") for t in tasks}
    out: list[SweepFinding] = []
    for g in tasks:
        holder = g.field("holder") or ""
        if not (g.is_gate and g.is_open and holder.startswith("ext:")):
            continue
        if not g.followup or not valid_date(g.followup):
            continue
        late = (today - date.fromisoformat(g.followup)).days
        if late > 0 and f"gate:{g.id}" not in covered:
            out.append(
                SweepFinding(
                    "OVERDUE-GATE",
                    (g.id,),
                    f"{g.id} waits on {holder[4:]} and was due a follow-up on {g.followup}, "
                    f"{late} day(s) ago",
                    {
                        "days_overdue": str(late),
                        "followup_due": (today + timedelta(days=FOLLOWUP_DAYS)).isoformat(),
                        "holder": holder,
                    },
                )
            )
    return out
