"""T-KH-57: lint reports every plant in the wiki-01 vault, and nothing else (KH-57)."""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path

import pytest
from helpers import report
from wiki_rig import fixture_vault, tree_hashes
from wiki_truth import load_truth, score

from knowledgeharness.memory import ObsidianStore, lint_vault
from knowledgeharness.scoring import Rate

TODAY = date(2026, 11, 20)


def _lint(vault: Path):  # type: ignore[no-untyped-def]
    return lint_vault(ObsidianStore(vault, None), vault, today=TODAY)


def test_lint_reports_every_plant_and_no_extra(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    before = tree_hashes(vault)
    result = _lint(vault)
    s = score(result.findings)
    report("wiki-01 plants caught", Rate(len(s.caught), len(s.caught) + len(s.missed)))
    print(f"extras: {[(f.code, f.page, f.statement) for f in s.extras]}")
    assert s.missed == [] and s.caught == [p["id"] for p in load_truth()["plants"]]
    assert s.extras == []
    assert tree_hashes(vault) == before  # lint reads and writes nothing
    assert result.not_checked == []


@pytest.mark.parametrize("plant", [p["id"] for p in load_truth()["plants"]], ids=lambda x: str(x))
def test_each_plant_is_reported_by_its_own_check(plant: str, tmp_path: Path) -> None:
    s = score(_lint(fixture_vault(tmp_path)).findings)
    assert plant in s.caught


def test_lint_counts_statements_by_status(tmp_path: Path) -> None:
    result = _lint(fixture_vault(tmp_path))
    truth = load_truth()
    assert result.statements == truth["statement_count"] == 19
    assert result.verified == len(truth["verified_statements"]) == 1
    assert result.relayed == 18


def test_removing_the_raw_sources_says_not_checked_and_invents_no_finding(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    shutil.rmtree(vault / "raw")
    result = _lint(vault)
    causes = " ".join(c for _what, c in result.not_checked)
    assert "raw" in causes
    source_codes = {
        "SOURCE NOT FOUND", "QUOTE NOT ON PAGE", "LOW SUPPORT", "HEDGE DROPPED",
        "NUMBER NOT IN PASSAGE", "SOURCE CHANGED",
    }  # fmt: skip
    assert not source_codes & {f.code for f in result.findings}
    assert result.verified == 0  # nothing was verified, because nothing could be read
    assert "ORPHAN PAGE" in {f.code for f in result.findings}  # page checks still ran


def test_one_unreadable_source_is_a_finding_for_its_statements_only(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    (vault / "raw" / "pell-1867.md").unlink()
    found = [f for f in _lint(vault).findings if f.code == "SOURCE NOT FOUND"]
    assert {f.page for f in found} == {"wiki/calder-mill.md", "wiki/sewer-works.md"}


def test_a_changed_raw_source_is_reported_on_the_pages_that_cite_it(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    path = vault / "raw" / "ostrander-1902.md"
    path.write_bytes(path.read_bytes() + b"\nAn added line.\n")
    found = [f for f in _lint(vault).findings if f.code == "SOURCE CHANGED"]
    assert {f.page for f in found} == {"wiki/mill-closure-date.md", "wiki/old-quay.md"}


def test_the_index_and_log_of_the_fixture_are_consistent(tmp_path: Path) -> None:
    codes = {f.code for f in _lint(fixture_vault(tmp_path)).findings}
    assert not codes & {"NOT IN INDEX", "INDEX ENTRY WITHOUT PAGE", "LOG MALFORMED"}


def test_a_vault_with_no_index_or_log_says_not_checked(tmp_path: Path) -> None:
    vault = fixture_vault(tmp_path)
    (vault / "index.md").unlink()
    (vault / "log.md").unlink()
    result = _lint(vault)
    assert {w for w, _c in result.not_checked} >= {"index", "log"}
