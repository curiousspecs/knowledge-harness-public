"""The kh command shell."""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import FIXTURES_ROOT
from helpers import write_store

from knowledgeharness import __version__
from knowledgeharness.cli import main
from knowledgeharness.clock import FixedClock


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_records_verify_clean_and_broken(
    store_path: Path, clock: FixedClock, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = write_store(store_path, clock, 3)
    assert main(["records", "verify", str(store_path)]) == 0
    assert "3 record(s)" in capsys.readouterr().out
    store_path.write_bytes(b"".join(lines[:2]) + lines[2][:-4])
    assert main(["records", "verify", str(store_path)]) == 1
    out = capsys.readouterr().out
    assert "line 3" in out and "torn-tail" in out


def test_fixtures_check(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fixtures", "check", "--root", str(FIXTURES_ROOT)]) == 0
    out = capsys.readouterr().out
    assert "note-01" in out and "mailbox-01" in out
    for name in ("note-02", "holdings-01", "spans-01", "project-01", "deposit-01", "todo-01"):
        assert f"{name}: inputs match" in out
    assert "manifest: every file listed and matching" in out


def test_fixtures_prepare(tmp_path: Path) -> None:
    run = tmp_path / "run"
    assert main(["fixtures", "prepare", "note-01", str(run), "--root", str(FIXTURES_ROOT)]) == 0
    assert (run / "input" / "note.md").exists()


def test_records_conformance(capsys: pytest.CaptureFixture[str]) -> None:
    vectors = Path(__file__).resolve().parents[1] / "docs" / "spec" / "vectors"
    assert main(["records", "conformance", str(vectors)]) == 0


def test_records_drift(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["records", "drift"]) == 0
    assert "e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46" in capsys.readouterr().out


def test_vendored_command_line_verifies(store_path: Path, clock: FixedClock) -> None:
    from knowledgeharness.records.__main__ import main as records_main

    write_store(store_path, clock, 2)
    assert records_main(["verify", str(store_path)]) == 0


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
