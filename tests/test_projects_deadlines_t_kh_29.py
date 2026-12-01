"""T-KH-29 (KH-29): a deadline in a source document and absent from the calendar is reported with
the source named; the calendar is read in the same run, and unread means "not checked"."""

from __future__ import annotations

from pathlib import Path

from helpers import report
from helpers_projects import project_dir

from knowledgeharness.projects.deadlines import (
    CalendarUnreadable,
    CalEvent,
    check_deadlines,
    load_calendar_export,
)
from knowledgeharness.projects.project import load_project
from knowledgeharness.scoring import Rate


def test_the_plant_is_reported_with_its_source_and_the_clean_deadline_is_quiet(
    tmp_path: Path,
) -> None:
    root = project_dir(tmp_path)
    check = check_deadlines(
        load_project(root), lambda: load_calendar_export(root / "calendar.json")
    )
    assert check.not_checked is None
    [finding] = check.findings
    assert (finding.obligation_id, finding.kind) == ("OBL-002", "NOT-ON-CALENDAR")
    assert finding.source == "sources/fellowship-call.md"
    assert finding.due == "2027-03-12"
    report("T-KH-29 plant reported", Rate(1, 1))
    report(
        "T-KH-29 clean deadline quiet",
        Rate(int(not any(f.obligation_id == "OBL-001" for f in check.findings)), 1),
    )
    assert check.checked == 2  # the two obligations that carry a due date


def test_an_unreadable_calendar_is_not_checked_never_clean(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    check = check_deadlines(load_project(root), lambda: load_calendar_export(root / "missing.json"))
    assert check.findings == []
    assert check.not_checked is not None and "missing.json" in check.not_checked

    (root / "calendar.json").write_text("{not json", encoding="utf-8")
    check = check_deadlines(
        load_project(root), lambda: load_calendar_export(root / "calendar.json")
    )
    assert check.not_checked is not None


def test_an_empty_calendar_reports_every_deadline_not_a_silent_pass(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    check = check_deadlines(load_project(root), lambda: [])
    assert sorted(f.obligation_id for f in check.findings) == ["OBL-001", "OBL-002"]


def test_a_link_to_an_event_that_is_missing_or_on_another_day_is_reported(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    project = load_project(root)
    [lo_i] = [i for i in project.items if i.fields["id"] == "OBL-001"]
    events = load_calendar_export(root / "calendar.json")

    lo_i.set_field("cal_event", "evt-p99")
    kinds = {f.obligation_id: f.kind for f in check_deadlines(project, lambda: events).findings}
    assert kinds["OBL-001"] == "LINK-BROKEN"

    lo_i.set_field("cal_event", "evt-p05")  # exists, but on 2027-02-05
    kinds = {f.obligation_id: f.kind for f in check_deadlines(project, lambda: events).findings}
    assert kinds["OBL-001"] == "LINK-MISMATCH"


def test_dates_match_all_day_and_timed_events_in_the_events_own_zone() -> None:
    from knowledgeharness.projects.deadlines import event_covers

    assert event_covers(CalEvent("a", "x", "2027-01-29", "2027-01-30"), "2027-01-29")
    assert not event_covers(
        CalEvent("a", "x", "2027-01-29", "2027-01-30"), "2027-01-30"
    )  # exclusive
    assert event_covers(CalEvent("b", "x", "2027-03-18", "2027-03-20"), "2027-03-19")
    timed = CalEvent("c", "x", "2026-10-14T23:30:00-04:00", "2026-10-15T00:30:00-04:00")
    assert event_covers(timed, "2026-10-14") and event_covers(timed, "2026-10-15")


def test_a_source_document_that_is_not_there_is_reported(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    (root / "sources" / "fellowship-call.md").unlink()
    check = check_deadlines(
        load_project(root), lambda: load_calendar_export(root / "calendar.json")
    )
    kinds = {(f.obligation_id, f.kind) for f in check.findings}
    assert ("OBL-001", "SOURCE-MISSING") in kinds and ("OBL-002", "SOURCE-MISSING") in kinds


def test_calendar_unreadable_error_names_the_cause(tmp_path: Path) -> None:
    try:
        load_calendar_export(tmp_path / "nope.json")
    except CalendarUnreadable as exc:
        assert "nope.json" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected CalendarUnreadable")
