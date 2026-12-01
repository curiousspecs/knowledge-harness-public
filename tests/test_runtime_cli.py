"""The runtime commands of `kh`."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from helpers import make_profile, wait_exit

from knowledgeharness.cli import main
from knowledgeharness.clock import FixedClock, SystemClock
from knowledgeharness.runtime.artifacts import record_artifact
from knowledgeharness.runtime.installer import install_plan
from knowledgeharness.runtime.runs import RunLog, start_detached


def profile_file(tmp_path: Path) -> Path:
    f = tmp_path / "profile.toml"
    f.write_text(
        f'data_root = "{(tmp_path / "data").as_posix()}"\ntimezone = "UTC"\n'
        "[numbers]\nheartbeat_s = 0.2\nstale_s = 1.0\n",
        encoding="utf-8",
    )
    return f


def test_runs_check_reports_a_finished_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f = profile_file(tmp_path)
    run = start_detached(
        make_profile(tmp_path), [sys.executable, "-c", "pass"], clock=SystemClock()
    )
    wait_exit(run.popen)
    assert main(["--profile", str(f), "runs", "check"]) == 0
    assert run.run_id in capsys.readouterr().out


def test_runs_check_exits_nonzero_on_a_stale_run(
    tmp_path: Path,
    clock: FixedClock,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    f = profile_file(tmp_path)
    RunLog(make_profile(tmp_path), SystemClock()).start(trigger="manual", command=("x",))
    import time

    time.sleep(1.3)  # no heartbeat ever: stale after 1.0 s
    assert main(["--profile", str(f), "runs", "check"]) == 1
    assert "STALE" in capsys.readouterr().out


def test_trace_exits_nonzero_on_an_orphan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f = profile_file(tmp_path)
    profile = make_profile(tmp_path)
    stray = profile.path("artifacts", "x.md")
    stray.parent.mkdir(parents=True)
    stray.write_text("x", encoding="utf-8")
    assert main(["--profile", str(f), "trace"]) == 1
    assert "artifacts/x.md" in capsys.readouterr().out
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 15, tzinfo=__import__("datetime").UTC)
    )
    rid = RunLog(profile, clock).start(trigger="manual", command=("x",))
    record_artifact(profile, stray, run_id=rid, inputs=[], clock=clock)
    assert main(["--profile", str(f), "trace"]) == 0


def test_schedule_list_and_run_due_with_no_jobs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    f = profile_file(tmp_path)
    assert main(["--profile", str(f), "schedule", "list"]) == 0
    assert main(["--profile", str(f), "schedule", "run-due"]) == 0
    assert "no jobs" in capsys.readouterr().out


def test_gateway_routes_prints_a_table(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    f = tmp_path / "profile.toml"
    f.write_text(
        f'data_root = "{(tmp_path / "data").as_posix()}"\n'
        '[[gateway.models]]\nname = "small"\nroute = "local"\nsize = 3\n',
        encoding="utf-8",
    )
    assert main(["--profile", str(f), "gateway", "routes", "extract"]) == 0
    out = capsys.readouterr().out
    assert "extract" in out and "refused" in out  # no quality record: not routed locally


def test_install_plan_for_each_platform() -> None:
    posix = install_plan("linux", Path("/p/profile.toml"), python="/usr/bin/python3")
    assert posix.platform == "posix" and "crontab" in posix.argv[0]
    assert "schedule run-due" in posix.entry and "--profile /p/profile.toml" in posix.entry
    win = install_plan("win32", Path("C:/p/profile.toml"), python="C:/py/python.exe")
    assert win.platform == "windows" and win.argv[0] == "schtasks"
    assert "schedule run-due" in " ".join(win.argv)
