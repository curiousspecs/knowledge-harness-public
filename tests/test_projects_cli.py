"""`kh project ...`: scaffold, register, check, reports, rulings and gates from the command line."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from helpers_projects import FIXTURES_ROOT

from knowledgeharness.cli import main
from knowledgeharness.fixtures import prepare_run


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    path = tmp_path / "profile.toml"
    path.write_text(
        f'data_root = "{(tmp_path / "data").as_posix()}"\ntimezone = "UTC"\n', encoding="utf-8"
    )
    return path


def kh(profile: Path, *argv: str) -> int:
    return main(["--profile", str(profile), *argv])


def test_new_register_and_check_on_a_fresh_project(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        kh(
            profile,
            "project",
            "new",
            "--title",
            "Essay",
            "--priority",
            "2",
            "--deliverable",
            "paper",
        )
        == 0
    )
    assert "PRJ-001" in capsys.readouterr().out
    assert (tmp_path / "data" / "projects" / "PRJ-001" / "RECORD.md").is_file()
    assert kh(profile, "project", "register") == 0
    assert "PRJ-001" in capsys.readouterr().out
    assert kh(profile, "project", "check") == 0


def test_check_exits_1_and_names_findings_on_the_fixture(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = prepare_run(FIXTURES_ROOT, "project-01", tmp_path / "run")
    dest = tmp_path / "data" / "projects"
    dest.mkdir(parents=True)
    shutil.copytree(run / "input", dest / "PRJ-001")
    shutil.move(str(dest / "PRJ-001" / "PROJECT_REGISTER.md"), str(dest / "PROJECT_REGISTER.md"))
    assert kh(profile, "project", "ruling", "import", "PRJ-001") == 0
    capsys.readouterr()
    code = kh(
        profile,
        "project",
        "check",
        "PRJ-001",
        "--calendar",
        str(dest / "PRJ-001" / "calendar.json"),
        "--on",
        "2026-11-16",
    )
    out = capsys.readouterr().out
    assert code == 1
    assert "ACT-002 UNHARVESTED" in out and "OBL-002" in out and "2026-11-02" in out
    assert "register" in out.lower() and "edited" in out.lower()
    assert (
        kh(
            profile,
            "project",
            "status",
            "PRJ-001",
            "--claims",
            "status/claims-2026-11-16.md",
            "--on",
            "2026-11-16",
        )
        == 0
    )
    text = capsys.readouterr().out
    assert (
        "## VERIFIED" in text and "## RELAYED" in text and "R-2026-09-14-abstract-deadline" in text
    )
    assert kh(profile, "project", "standup", "PRJ-001", "--on", "2026-11-16") == 0
    assert "## Open loops" in capsys.readouterr().out


def test_gate_commands_refuse_and_then_advance(
    profile: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        kh(
            profile,
            "project",
            "gate",
            "advance",
            "piece-1",
            "--scheme",
            "programme",
            "--past",
            "G1",
        )
        == 1
    )
    assert "G1" in capsys.readouterr().out
    assert (
        kh(
            profile,
            "project",
            "gate",
            "record",
            "piece-1",
            "--scheme",
            "programme",
            "--gate",
            "G1",
            "--decision",
            "PASSED",
            "--words",
            "Go.",
            "--source",
            "chat:2026-11-16",
        )
        == 0
    )
    assert (
        kh(
            profile,
            "project",
            "gate",
            "advance",
            "piece-1",
            "--scheme",
            "programme",
            "--past",
            "G1",
        )
        == 0
    )
    assert (
        kh(
            profile,
            "project",
            "gate",
            "record",
            "piece-2",
            "--scheme",
            "programme",
            "--gate",
            "G1",
            "--decision",
            "PASSED",
            "--words",
            "",
            "--source",
            "chat:2026-11-16",
        )
        == 1
    )
