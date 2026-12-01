"""T-KH-31 (KH-31): a dated "Revisit if" is raised on its date and not the day before; a free-text
condition is listed for review and never raised by date."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from helpers import make_profile, report
from helpers_projects import project_dir

from knowledgeharness.clock import FixedClock
from knowledgeharness.projects.project import load_project
from knowledgeharness.projects.revisits import check_revisits
from knowledgeharness.scoring import Rate


def _states(tmp_path: Path, clock: FixedClock) -> dict[str, str]:
    today = make_profile(tmp_path).local_date(clock.now())
    return {
        r.decision_id: r.state for r in check_revisits(load_project(project_dir(tmp_path)), today)
    }


def test_raised_exactly_from_its_date(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 11, 30, 23, 59, 59, tzinfo=UTC))
    day_before = _states(tmp_path, clock)["DEC-002"]
    clock.advance(timedelta(seconds=1))  # the injected clock crosses midnight (fault F6)
    on_date = _states(tmp_path, clock)["DEC-002"]
    clock.advance(timedelta(days=30))
    later = _states(tmp_path, clock)["DEC-002"]
    assert (day_before, on_date, later) == ("PENDING", "RAISED", "RAISED")
    report(
        "T-KH-31 raised from the date, not before",
        Rate(int(on_date == "RAISED") + int(day_before != "RAISED"), 2),
    )


def test_a_free_text_condition_is_for_review_and_never_raised_by_date(tmp_path: Path) -> None:
    for when in (datetime(2026, 11, 16, tzinfo=UTC), datetime(2030, 1, 1, tzinfo=UTC)):
        assert _states(tmp_path, FixedClock(when))["DEC-001"] == "FOR-REVIEW"


def test_a_revisit_date_that_is_not_a_date_is_for_review_with_the_reason(tmp_path: Path) -> None:
    root = project_dir(tmp_path)
    path = root / "decisions" / "2026-10-20-venue.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "revisit_on:\n", "revisit_on: when the quote arrives\n"
        ),
        encoding="utf-8",
    )
    [rev] = [
        r
        for r in check_revisits(load_project(root), datetime(2027, 1, 1, tzinfo=UTC).date())
        if r.decision_id == "DEC-001"
    ]
    assert rev.state == "FOR-REVIEW" and "not machine-checkable" in rev.note
