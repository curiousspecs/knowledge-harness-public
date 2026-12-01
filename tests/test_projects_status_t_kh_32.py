"""T-KH-32 (KH-32, BR status report): VERIFIED and RELAYED are separate lists; a claim is VERIFIED
only if its artifact was opened in this run. KH-48: a claim contradicting a live ruling is blocked
from the report and the ruling is cited."""

from __future__ import annotations

from pathlib import Path

from helpers import report
from helpers_projects import TODAY, fixture_projects_root, make_ctx

from knowledgeharness.projects.project import load_project
from knowledgeharness.projects.report import parse_claims, status_report, write_report
from knowledgeharness.projects.rulings import RulingRegister
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate

CLAIMS = "status/claims-2026-11-16.md"


def _report(tmp_path: Path, *, with_rulings: bool = True):  # type: ignore[no-untyped-def]
    ctx = make_ctx(tmp_path)
    project = load_project(fixture_projects_root(tmp_path) / "PRJ-001")
    rulings = None
    if with_rulings:
        rulings = RulingRegister(ctx)
        rulings.import_items(project)
    return ctx, project, status_report(project, CLAIMS, today=TODAY, rulings=rulings)


def test_the_two_lists_are_separate_and_each_claim_is_in_the_right_one(tmp_path: Path) -> None:
    _ctx, _project, rep = _report(tmp_path)
    assert [c.n for c in rep.verified] == [2, 5]
    assert [c.n for c in rep.relayed] == [3, 4]  # no artifact; artifact not on disk
    assert [c.n for c in rep.blocked] == [1]
    assert not {c.n for c in rep.verified} & {c.n for c in rep.relayed}
    report(
        "T-KH-32 plants in RELAYED", Rate(sum(n in {c.n for c in rep.relayed} for n in (3, 4)), 2)
    )
    report(
        "T-KH-32 clean claims in VERIFIED",
        Rate(sum(n in {c.n for c in rep.verified} for n in (2, 5)), 2),
    )


def test_verified_means_opened_in_this_run(tmp_path: Path) -> None:
    _ctx, project, rep = _report(tmp_path)
    assert sorted(rep.opened) == ["artifacts/committee-list.md", "artifacts/reading-room-notes.md"]
    (project.root / "artifacts" / "committee-list.md").unlink()
    again = status_report(project, CLAIMS, today=TODAY, rulings=None)
    assert 2 in [c.n for c in again.relayed] and 2 not in [c.n for c in again.verified]


def test_the_blocked_claim_cites_the_live_ruling_and_is_in_neither_list(tmp_path: Path) -> None:
    _ctx, _project, rep = _report(tmp_path)
    [blocked] = rep.blocked
    assert "R-2026-09-14-abstract-deadline" in blocked.note and "5 February 2027" in blocked.note
    text = rep.text
    assert "22 January 2027" in text.split("## BLOCKED")[1].split("## ")[0]
    assert "22 January 2027" not in text.split("## VERIFIED")[1].split("## BLOCKED")[0]


def test_with_no_rulings_register_the_report_says_the_claims_were_not_checked(
    tmp_path: Path,
) -> None:
    _ctx, _project, rep = _report(tmp_path, with_rulings=False)
    assert rep.blocked == []
    assert "not checked against rulings" in rep.text.lower()
    assert 1 in [c.n for c in rep.relayed]  # still no artifact, so still only relayed


def test_the_claims_table_is_read_with_its_artifact_column() -> None:
    claims = parse_claims(
        "| # | Claim | Artifact |\n| --: | :-- | :-- |\n| 1 | A | |\n| 2 | B | x/y.md |\n"
    )
    assert [(c.n, c.text, c.artifact) for c in claims] == [(1, "A", None), (2, "B", "x/y.md")]


def test_an_artifact_path_outside_the_project_is_never_opened(tmp_path: Path) -> None:
    root = fixture_projects_root(tmp_path) / "PRJ-001"
    (root.parent / "secret.md").write_text("x\n", encoding="utf-8")
    (root / "status" / "claims-x.md").write_text(
        "| # | Claim | Artifact |\n| --: | :-- | :-- |\n| 1 | Leaky. | ../secret.md |\n",
        encoding="utf-8",
    )
    rep = status_report(load_project(root), "status/claims-x.md", today=TODAY, rulings=None)
    assert rep.verified == [] and rep.opened == []


def test_the_report_is_written_once_with_its_two_lists_in_a_record(tmp_path: Path) -> None:
    ctx, _project, rep = _report(tmp_path)
    path = write_report(ctx, rep)
    assert path.read_text(encoding="utf-8") == rep.text
    [row] = read_data(ctx.profile.path("reports.jsonl"), "status_report")
    assert row["verified"][0]["artifact"] == "artifacts/committee-list.md"
    assert [r["n"] for r in row["relayed"]] == [3, 4] and row["run_id"] == ctx.run_id
    try:
        write_report(ctx, rep)
    except FileExistsError:
        pass
    else:  # pragma: no cover
        raise AssertionError("a second report for the same day and project must be refused")
