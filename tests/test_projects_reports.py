"""The standup and weekly review reports (BR), and the project check that feeds them. Each
planted finding of the project-files fixture shows up under its section; a source that could not
be read is listed under Not checked, never left out."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from helpers import report
from helpers_projects import TODAY, fixture_projects_root, make_ctx

from knowledgeharness.projects.deadlines import CalendarUnreadable, load_calendar_export
from knowledgeharness.projects.project import load_project
from knowledgeharness.projects.report import (
    movement,
    project_findings,
    record_seen,
    standup_report,
    weekly_review,
)
from knowledgeharness.projects.rulings import RulingRegister
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate


def _findings(tmp_path: Path, *, calendar_ok: bool = True, today: date = TODAY):  # type: ignore[no-untyped-def]
    ctx = make_ctx(tmp_path)
    root = fixture_projects_root(tmp_path)
    project = load_project(root / "PRJ-001")
    rulings = RulingRegister(ctx)
    rulings.import_items(project)

    def calendar():  # type: ignore[no-untyped-def]
        if not calendar_ok:
            raise CalendarUnreadable("calendar export not found")
        return load_calendar_export(project.root / "calendar.json")

    return (
        ctx,
        project,
        project_findings(
            ctx,
            project,
            projects_root=root,
            today=today,
            calendar=calendar,
            rulings=rulings,
            claims="status/claims-2026-11-16.md",
        ),
    )


def _section(text: str, title: str) -> str:
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]


def test_the_standup_lists_every_planted_finding_under_its_section(tmp_path: Path) -> None:
    _ctx, _project, found = _findings(tmp_path)
    text = standup_report(found)
    loops = _section(text, "Open loops")
    assert "ACT-002" in loops and "notes" in loops and "follow-up paper" in loops
    assert "OBL-002" in loops and "sources/fellowship-call.md" in loops
    assert "DEC-001" in loops  # the free-text revisit, listed for review
    commitments = _section(text, "Unkept commitments")
    assert "OBL-010" in commitments and "2026-11-02" in commitments
    assert "2026-11-16" not in commitments  # due today is not missed
    assert "OBL-010" in _section(text, "Due today")
    blockers = _section(text, "Blockers")
    assert "register" in blockers.lower() and "PRJ-001" in blockers
    assert "claim 1" in blockers.lower() and "R-2026-09-14-abstract-deadline" in blockers
    # clean negatives stay out
    for quiet in ("ACT-001", "ACT-003", "OBL-011", "OBL-001", "DEC-002"):
        assert quiet not in loops + commitments, quiet
    surfaced = [
        "ACT-002" in loops,  # plant 1
        "OBL-002" in loops,  # plant 2
        "2026-11-02" in commitments,  # plant 3
        "R-2026-09-14-abstract-deadline" in blockers,  # plant 7
        "PRJ-001" in blockers and "register" in blockers.lower(),  # plant 8
        "DEC-001" in loops,  # plant 9
    ]
    report("standup: planted findings it should surface (6 of the 9)", Rate(sum(surfaced), 6))


def test_the_dated_revisit_appears_on_its_date_only(tmp_path: Path) -> None:
    before = standup_report(_findings(tmp_path / "a", today=date(2026, 11, 30))[2])
    on = standup_report(_findings(tmp_path / "b", today=date(2026, 12, 1))[2])
    assert "DEC-002" not in _section(before, "Open loops")
    assert "DEC-002" in _section(on, "Open loops") and "raised" in _section(on, "Open loops")


def test_an_unreadable_calendar_is_listed_under_not_checked(tmp_path: Path) -> None:
    _ctx, _project, found = _findings(tmp_path, calendar_ok=False)
    text = standup_report(found)
    assert "OBL-002" not in _section(text, "Open loops")  # no finding is invented
    assert "calendar" in _section(text, "Not checked").lower()
    assert "all sources read" not in text


def test_the_weekly_review_has_movement_stale_and_decisions_required(tmp_path: Path) -> None:
    ctx, project, found = _findings(tmp_path)
    first = weekly_review(found, movement(ctx, project))
    assert "first load" in _section(first, "Movement").lower()
    record_seen(ctx, project)
    assert len(read_data(ctx.profile.path("projects.jsonl"), "project_item_seen")) >= 12
    path = project.root / "RECORD.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("stage: DRAFTING", "stage: REVISING"),
        encoding="utf-8",
    )
    (project.root / "obligations" / "new.md").write_text(
        "---\nkind: obligation\nid: OBL-020\ntitle: New\ndue: 2027-05-01\n"
        "source: sources/fellowship-call.md\nrecurrence: none\n---\n",
        encoding="utf-8",
    )
    changed = load_project(project.root)
    moves = movement(ctx, changed)
    assert any("RECORD.md" in m and "changed" in m for m in moves)
    assert any("obligations/new.md" in m and "new" in m for m in moves)
    review = weekly_review(found, moves)
    assert "RECORD.md" in _section(review, "Movement")
    assert "DEC-001" in _section(review, "Decisions required")
    assert "OBL-010" in _section(review, "Broken commitments")


def test_a_record_not_verified_for_thirty_days_is_stale(tmp_path: Path) -> None:
    fresh = weekly_review(_findings(tmp_path / "a", today=date(2026, 12, 10))[2], [])  # 30 days
    stale = weekly_review(_findings(tmp_path / "b", today=date(2026, 12, 11))[2], [])  # 31 days
    assert "PRJ-001" not in _section(fresh, "Stale")
    assert "PRJ-001" in _section(stale, "Stale")


def test_the_check_writes_what_it_loaded_as_records_that_name_the_run(tmp_path: Path) -> None:
    ctx, project, _found = _findings(tmp_path)
    record_seen(ctx, project)
    rows = read_data(ctx.profile.path("projects.jsonl"), "project_item_seen")
    assert all(r["run_id"] == ctx.run_id and len(r["sha256"]) == 64 for r in rows)
    record_seen(ctx, project)  # an unchanged item is not recorded twice
    assert len(read_data(ctx.profile.path("projects.jsonl"), "project_item_seen")) == len(rows)
