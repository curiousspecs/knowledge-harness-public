"""T-KH-30 (KH-30): a recurring obligation is expanded into dated occurrences and a skipped one is
reported with its date; a complete series is quiet."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from helpers import report
from helpers_projects import TODAY, project_dir

from knowledgeharness.projects.project import load_project
from knowledgeharness.projects.recurrence import (
    RecurrenceError,
    check_series,
    parse_rule,
)
from knowledgeharness.scoring import Rate


def _series(tmp_path: Path, today: date = TODAY) -> dict[str, object]:
    project = load_project(project_dir(tmp_path))
    return {
        s.item_id: s
        for i in project.items_of("obligation")
        if (s := check_series(i, today)) is not None
    }


def test_the_skipped_occurrence_is_reported_and_today_is_not_missed(tmp_path: Path) -> None:
    series = _series(tmp_path)
    weekly, fortnightly = series["OBL-010"], series["OBL-011"]
    assert weekly.missed == [date(2026, 11, 2)]  # type: ignore[attr-defined]
    assert weekly.due_today == [date(2026, 11, 16)]  # type: ignore[attr-defined]
    assert weekly.next_due == date(2026, 11, 16)  # type: ignore[attr-defined]
    assert fortnightly.missed == []  # type: ignore[attr-defined]
    assert fortnightly.next_due == date(2026, 11, 27)  # type: ignore[attr-defined]
    report("T-KH-30 plant reported", Rate(int(weekly.missed == [date(2026, 11, 2)]), 1))  # type: ignore[attr-defined]
    report("T-KH-30 complete series quiet", Rate(int(fortnightly.missed == []), 1))  # type: ignore[attr-defined]


def test_the_day_after_without_a_record_becomes_missed(tmp_path: Path) -> None:
    weekly = _series(tmp_path, date(2026, 11, 17))["OBL-010"]
    assert weekly.missed == [date(2026, 11, 2), date(2026, 11, 16)]  # type: ignore[attr-defined]
    before = _series(tmp_path, date(2026, 11, 15))["OBL-010"]
    assert before.due_today == []  # type: ignore[attr-defined]


def test_a_series_across_a_month_boundary_has_every_date() -> None:
    from knowledgeharness.projects.recurrence import expected_dates

    rule = parse_rule("every second Friday")
    assert rule is not None
    got = expected_dates(rule, date(2026, 10, 2), date(2026, 11, 13))
    assert got == [date(2026, 10, 2), date(2026, 10, 16), date(2026, 10, 30), date(2026, 11, 13)]


def test_an_occurrence_marked_skipped_on_purpose_is_accounted_for(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    path = root / "obligations" / "minute-queue-check.md"
    text = path.read_text(encoding="utf-8")
    text = text.replace(
        "  - date: 2026-11-09\n", "  - date: 2026-11-02\n    state: skipped\n  - date: 2026-11-09\n"
    )
    path.write_text(text, encoding="utf-8")
    weekly = next(
        check_series(i, TODAY)
        for i in load_project(root).items_of("obligation")
        if i.fields["id"] == "OBL-010"
    )
    assert weekly is not None and weekly.missed == []


@pytest.mark.parametrize("text", ["monthly on the 3rd", "every other day", "weekly on Someday"])
def test_a_rule_the_harness_cannot_expand_is_refused_not_ignored(text: str) -> None:
    with pytest.raises(RecurrenceError):
        parse_rule(text)


def test_a_start_date_off_the_rules_weekday_is_a_problem(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    path = root / "obligations" / "backup-check.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("start: 2026-10-02", "start: 2026-10-03"),
        encoding="utf-8",
    )
    [problem] = [
        s.problems
        for i in load_project(root).items_of("obligation")
        if (s := check_series(i, TODAY)) is not None and s.item_id == "OBL-011"
    ]
    assert problem and "Friday" in problem[0]


def test_an_obligation_with_no_recurrence_is_not_a_series(tmp_path: Path) -> None:
    project = load_project(project_dir(tmp_path))
    [one] = [i for i in project.items_of("obligation") if i.fields["id"] == "OBL-001"]
    assert check_series(one, TODAY) is None
