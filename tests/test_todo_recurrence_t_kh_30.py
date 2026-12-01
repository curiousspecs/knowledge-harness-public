"""T-KH-30 / KH-30: recurring tasks. A weekly task across a month boundary with one occurrence
missing reports the skipped occurrence with its date; a complete series is quiet."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from helpers import report
from helpers_todos import TODAY
from test_todo_lint_t_kh_19 import HEAD

from knowledgeharness.clock import FixedClock
from knowledgeharness.scoring import Rate
from knowledgeharness.todos import TodoRefused, TodoStore

RULE = "🔁 weekly on Monday"


def occurrence(origin: str, task_id: str, due: str, status: str = " ", extra: str = "") -> str:
    src = "talk:2026-10-19" if due == "2026-10-19" else f"recur:{origin}:{due}"
    tail = f" ✅ {due}" if status == "x" else ""
    done = " @evidence:walk:2026-10-20 @by:owner" if status == "x" else ""
    return (
        f"- [{status}] Send the weekly digest @src:{src}{done} 🆔 {task_id} 🔼 {RULE} "
        f"➕ 2026-10-19 📅 {due}{tail}{extra}"
    )


def series_folder(tmp_path: Path, dues: dict[str, str], *, skip: tuple[str, ...] = ()) -> Path:
    """AB-001 is the origin (2026-10-19). `dues` maps id to date; closed before today."""
    folder = tmp_path / "todos"
    folder.mkdir()
    open_, closed = [], []
    for task_id, due in dues.items():
        if due in skip:
            continue
        (open_ if due >= TODAY.isoformat() else closed).append(
            occurrence("AB-001", task_id, due, " " if due >= TODAY.isoformat() else "x")
        )
    text = (
        HEAD
        + "## Open\n\n" + "".join(f"{ln}\n" for ln in open_) + "\n## Gates\n\n"
        + "## Closed\n\n" + "".join(f"{ln}\n" for ln in reversed(closed))
    )  # fmt: skip
    (folder / "AB.md").write_text(text, encoding="utf-8", newline="")
    return folder


DATES = {
    "AB-001": "2026-10-19",
    "AB-002": "2026-10-26",
    "AB-003": "2026-11-02",
    "AB-004": "2026-11-09",
    "AB-005": "2026-11-16",
}


def store_of(folder: Path, today: datetime | None = None) -> TodoStore:
    return TodoStore(folder, clock=FixedClock(today or datetime(2026, 11, 16, 12, tzinfo=UTC)))


def skipped(store: TodoStore) -> list[str]:
    return [f.data["date"] for f in store.sweep().findings if f.kind == "SKIPPED-OCCURRENCE"]


def test_the_skipped_occurrence_across_a_month_boundary_is_reported_with_its_date(
    tmp_path: Path,
) -> None:
    folder = series_folder(tmp_path, DATES, skip=("2026-11-02",))
    found = skipped(store_of(folder))
    assert found == ["2026-11-02"]
    report("T-KH-30 plant reported", Rate(int(found == ["2026-11-02"]), 1))


def test_a_complete_series_is_quiet(tmp_path: Path) -> None:
    folder = series_folder(tmp_path, DATES)
    assert skipped(store_of(folder)) == []
    report("T-KH-30 complete series quiet", Rate(1, 1))


def test_todays_occurrence_is_due_not_missed_and_tomorrow_makes_it_missed(tmp_path: Path) -> None:
    folder = series_folder(tmp_path, {k: v for k, v in DATES.items() if v < "2026-11-16"})
    assert skipped(store_of(folder)) == []  # 11-16 is today: due, not missed
    assert skipped(store_of(folder, datetime(2026, 11, 17, 12, tzinfo=UTC))) == ["2026-11-16"]


def test_a_cancelled_occurrence_is_accounted_for(tmp_path: Path) -> None:
    folder = series_folder(tmp_path, DATES, skip=("2026-11-02",))
    store = store_of(folder)
    store.skip_occurrence("AB-001", "2026-11-02", evidence='said:"no digest that week"', by="owner")
    assert skipped(store) == []
    line = next(
        ln
        for ln in (folder / "AB.md").read_text(encoding="utf-8").splitlines()
        if "2026-11-02" in ln
    )
    assert "[-]" in line and "recur:AB-001:2026-11-02" in line


def test_closing_a_recurring_task_creates_the_next_occurrence(tmp_path: Path) -> None:
    folder = series_folder(tmp_path, {k: v for k, v in DATES.items() if v < "2026-11-16"})
    # AB-004 (11-09) is the last one made; the owner reopens and closes it today
    store = store_of(folder)
    store.reopen("AB-004")
    done = store.close("AB-004", evidence="walk:2026-11-16", by="owner")
    nxt = done.next_occurrence
    assert nxt is not None and nxt.due == "2026-11-16" and nxt.status == " "
    assert nxt.field("src") == "recur:AB-001:2026-11-16" and nxt.recur == "weekly on Monday"
    assert nxt.created == "2026-11-16" and nxt.deps == [] and nxt.field("evidence") is None
    assert store.close("AB-005", evidence="walk:2026-11-16", by="owner").next_occurrence is not None


def test_a_late_close_creates_the_next_date_from_today_and_the_gap_is_reported(
    tmp_path: Path,
) -> None:
    folder = series_folder(tmp_path, {k: v for k, v in DATES.items() if v < "2026-11-09"})
    store = store_of(folder, datetime(2026, 11, 17, 12, tzinfo=UTC))
    store.reopen("AB-003")
    done = store.close("AB-003", evidence="walk:2026-11-17", by="owner")
    assert done.next_occurrence is not None and done.next_occurrence.due == "2026-11-23"
    assert skipped(store) == ["2026-11-09", "2026-11-16"]


def test_the_due_date_must_fall_on_the_rules_weekday(tmp_path: Path) -> None:
    folder = series_folder(tmp_path, {"AB-001": "2026-10-19"})
    store = store_of(folder)
    with pytest.raises(TodoRefused) as info:
        store.add(
            "AB",
            "Send the digest",
            src="talk:2026-11-16",
            due="2026-11-17",
            recur="weekly on Monday",
        )
    assert info.value.code == "would-add-lint-error"
    with pytest.raises(TodoRefused):
        store.add(
            "AB",
            "Send the digest",
            src="talk:2026-11-16",
            due="2026-11-16",
            recur="every blue moon",
        )
    ok = store.add(
        "AB", "Send the digest", src="talk:2026-11-16", due="2026-11-16", recur="weekly on Monday"
    )
    assert ok.recur == "weekly on Monday"
