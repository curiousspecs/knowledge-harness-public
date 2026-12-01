"""`kh todo ...`: the exit codes the owner's tool uses (0 ok, 1 lint errors, 2 refused with
nothing written, 3 lock busy), on a scratch copy of `todo-01`."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from helpers_todos import FX_LIST, fixture_inputs

from knowledgeharness.cli import main
from knowledgeharness.records.locking import FileLock


@pytest.fixture
def profile(tmp_path: Path) -> Path:
    path = tmp_path / "profile.toml"
    path.write_text(
        f'data_root = "{(tmp_path / "data").as_posix()}"\ntimezone = "UTC"\n', encoding="utf-8"
    )
    return path


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    dest = tmp_path / "data" / "todos"
    dest.mkdir(parents=True)
    shutil.copy(fixture_inputs(tmp_path) / FX_LIST, dest / FX_LIST)
    return dest


def kh(profile: Path, *argv: str) -> int:
    return main(["--profile", str(profile), "todo", "--on", "2026-11-16", *argv])


def test_lint_exits_1_and_names_the_planted_close(
    profile: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert kh(profile, "lint") == 1
    out = capsys.readouterr().out
    assert "FX-014" in out and "closed without @evidence" in out and "closed without @by" in out


def test_a_refused_close_exits_2_and_writes_nothing(
    profile: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (folder / FX_LIST).read_bytes()
    assert kh(profile, "close", "FX-001", "--by", "owner") == 2
    assert "no-evidence" in capsys.readouterr().err
    assert (folder / FX_LIST).read_bytes() == before
    assert kh(profile, "close", "FX-001", "--by", "owner", "--evidence", "walk:2026-11-16") == 0
    assert "[x]" in next(
        ln for ln in (folder / FX_LIST).read_text(encoding="utf-8").splitlines() if "FX-001" in ln
    )


def test_a_busy_lock_exits_3(
    profile: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with FileLock(folder / ".todo.lock", timeout=1.0):
        assert (
            kh(
                profile,
                "--lock-timeout",
                "0.1",
                "close",
                "FX-001",
                "--by",
                "owner",
                "--evidence",
                "walk:2026-11-16",
            )
            == 3
        )
    assert "busy" in capsys.readouterr().err


def test_add_list_and_reconcile(
    profile: Path, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert kh(profile, "reconcile") == 0
    assert "follow-up FX-017" in capsys.readouterr().out  # the overdue gate FX-G001
    assert (
        kh(profile, "add", "FX", "Read the finding aid", "--src", "talk:2026-11-16", "--undated")
        == 0
    )
    assert "FX-018" in capsys.readouterr().out
    assert (
        kh(
            profile,
            "add",
            "FX",
            "Read the finding aid",
            "--src",
            "talk:2026-11-16",
            "--due",
            "2026-12-01",
        )
        == 2
    )
    capsys.readouterr()
    assert kh(profile, "list", "--section", "gates") == 0
    out = capsys.readouterr().out
    assert "FX-G001" in out and "FX-G002" in out and "FX-001" not in out
    assert kh(profile, "reconcile") == 0
    assert "nothing to reconcile" in capsys.readouterr().out


def test_sweep_reports_and_reads_the_calendar_it_is_given(
    profile: Path, folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cal = fixture_inputs(tmp_path) / "calendar.json"
    assert kh(profile, "sweep", "--calendar-export", str(cal), "--canary", "evt-b03") == 1
    out = capsys.readouterr().out
    assert (
        "NEAR-DUPLICATE" in out and "OVERDUE-GATE" in out and "CAL-DATE" in out and "FX-003" in out
    )
    assert kh(profile, "sweep", "--calendar-export", str(cal), "--canary", "evt-nope") == 1
    assert "not checked" in capsys.readouterr().out.lower()
    assert kh(profile, "sweep") == 1
    assert "calendar: not checked" in capsys.readouterr().out.lower()  # no calendar given


def test_import_and_export(
    profile: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    source = fixture_inputs(tmp_path) / FX_LIST
    assert kh(profile, "import", str(source)) == 0
    assert "FX" in capsys.readouterr().out
    dest = tmp_path / "exported.md"
    assert kh(profile, "export", "FX", str(dest)) == 0
    assert dest.read_bytes() == source.read_bytes()
