"""KH-48 (GR rulings register): a statement that contradicts a live ruling is blocked and the
ruling is cited; a superseded ruling is a record, not an error."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from helpers import report
from helpers_projects import TODAY, fixture_projects_root, make_ctx

from knowledgeharness.projects.project import load_project
from knowledgeharness.projects.rulings import RulingRegister, extract_dates
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate
from knowledgeharness.store import verify

SUPERSEDED = "Symposium abstracts are due on 22 January 2027."
LIVE = "R-2026-09-14-abstract-deadline"


def _register(tmp_path: Path) -> RulingRegister:
    ctx = make_ctx(tmp_path)
    register = RulingRegister(ctx)
    register.import_items(load_project(fixture_projects_root(tmp_path) / "PRJ-001"))
    return register


def test_the_planted_superseded_deadline_is_blocked_and_the_live_ruling_cited(
    tmp_path: Path,
) -> None:
    register = _register(tmp_path)
    verdict = register.check(SUPERSEDED, TODAY)
    assert not verdict.allowed
    assert verdict.ref == LIVE
    assert "5 February 2027" in verdict.reason and LIVE in verdict.reason
    report(
        "KH-48 superseded deadline blocked",
        Rate(int(not verdict.allowed and verdict.ref == LIVE), 1),
    )
    [block] = read_data(register.ctx.profile.path("rulings.jsonl"), "ruling_block")
    assert block["statement"] == SUPERSEDED and block["ruling_ref"] == LIVE


@pytest.mark.parametrize(
    "statement",
    [
        "Symposium abstracts are due on 5 February 2027.",  # the live ruling's own date
        "symposium abstracts are due on February 5, 2027",  # same date, written another way
        "Symposium abstracts are due on 2027-02-05.",
        "The fellowship letter of intent is due on 29 January 2027.",  # a different subject
        "The programme committee list is final.",  # no date at all
    ],
)
def test_statements_that_agree_with_the_rulings_or_are_about_something_else_pass(
    tmp_path: Path, statement: str
) -> None:
    verdict = _register(tmp_path).check(statement, TODAY)
    assert verdict.allowed, verdict.reason


def test_a_wrong_date_against_the_live_ruling_is_blocked_even_if_no_ruling_ever_held_it(
    tmp_path: Path,
) -> None:
    verdict = _register(tmp_path).check("Symposium abstracts are due on 1 March 2027.", TODAY)
    assert not verdict.allowed and verdict.ref == LIVE


def test_importing_is_idempotent_and_the_superseded_record_is_kept_not_flagged(
    tmp_path: Path,
) -> None:
    ctx = make_ctx(tmp_path)
    register = RulingRegister(ctx)
    project = load_project(fixture_projects_root(tmp_path) / "PRJ-001")
    first = register.import_items(project)
    again = register.import_items(project)
    assert (first.added, again.added, again.skipped) == (2, 0, 2)
    rows = read_data(ctx.profile.path("rulings.jsonl"), "ruling")
    assert {r["ref"] for r in rows} == {LIVE, "R-2026-06-02-abstract-deadline"}
    assert all(r["rul_id"].startswith("rul-") and r["run_id"] == ctx.run_id for r in rows)
    assert all(r["source"] and r["imported_from"].startswith("PRJ-001/rulings/") for r in rows)
    assert verify(ctx.profile.path("rulings.jsonl")).ok


def test_a_ruling_entered_by_the_owner_needs_his_words_and_a_source(tmp_path: Path) -> None:
    register = RulingRegister(make_ctx(tmp_path))
    with pytest.raises(ValueError, match="owner_words"):
        register.add(
            statement="X is due on 1 May 2027.",
            owner_words="",
            source="chat:2026-11-16",
            effective=TODAY,
        )
    rul = register.add(
        statement="X is due on 1 May 2027.",
        owner_words="X is due on the first of May.",
        source="chat:2026-11-16",
        effective=TODAY,
        subject="deadline:x",
        value="2027-05-01",
    )
    assert rul.startswith("rul-")
    assert not register.check("X is due on 2 May 2027.", TODAY).allowed


def test_a_later_ruling_supersedes_and_an_expired_one_stops_blocking(tmp_path: Path) -> None:
    register = RulingRegister(make_ctx(tmp_path))
    first = register.add(
        statement="Y is due on 1 May 2027.",
        owner_words="w",
        source="chat:2026-11-01",
        effective=date(2026, 11, 1),
        expires=date(2026, 12, 31),
    )
    assert not register.check("Y is due on 2 May 2027.", TODAY).allowed
    assert register.check("Y is due on 2 May 2027.", date(2027, 1, 1)).allowed  # expired
    register.add(
        statement="Y is due on 2 May 2027.",
        owner_words="w2",
        source="chat:2026-11-10",
        effective=date(2026, 11, 10),
        supersedes=first,
    )
    assert register.check("Y is due on 2 May 2027.", TODAY).allowed
    stale = register.check("Y is due on 1 May 2027.", TODAY)
    assert not stale.allowed and "2 May 2027" in stale.reason


def test_dates_are_read_in_three_forms() -> None:
    assert (
        extract_dates("on 5 February 2027, 2027-02-05 and February 5th, 2027")
        == [date(2027, 2, 5)] * 3
    )
