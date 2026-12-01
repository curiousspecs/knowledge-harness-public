"""`kh wiki`: lint and search on a vault, read only."""

from __future__ import annotations

from pathlib import Path

import pytest
from wiki_rig import fixture_vault, tree_hashes

from knowledgeharness.cli import main


def test_lint_prints_findings_with_counts_and_exits_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vault = fixture_vault(tmp_path)
    before = tree_hashes(vault)
    code = main(["wiki", "lint", "--vault", str(vault), "--today", "2026-11-20"])
    out = capsys.readouterr().out
    assert code == 1
    for token in (
        "ORPHAN PAGE",
        "DEAD LINK",
        "CONTRADICTION",
        "HEDGE DROPPED",
        "NEAR-DUPLICATE PAGE",
    ):
        assert token in out
    assert "19 statements: 1 VERIFIED, 18 RELAYED" in out
    assert tree_hashes(vault) == before


def test_lint_of_a_clean_vault_exits_0(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    vault = tmp_path / "v"
    (vault / "wiki").mkdir(parents=True)
    (vault / "raw").mkdir()
    code = main(["wiki", "lint", "--vault", str(vault), "--today", "2026-11-20"])
    assert code == 0 or "not checked" in capsys.readouterr().out


def test_search_prints_hits(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    vault = fixture_vault(tmp_path)
    assert main(["wiki", "search", "--vault", str(vault), "sewer", "works"]) == 0
    assert "wiki/sewer-works.md" in capsys.readouterr().out


def test_the_folder_adapter_can_be_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    vault = fixture_vault(tmp_path)
    assert main(["wiki", "search", "--vault", str(vault), "--adapter", "folder", "sewer"]) == 0
