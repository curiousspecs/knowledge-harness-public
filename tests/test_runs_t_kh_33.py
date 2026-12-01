"""T-KH-33 (KH-33) and fault F1: a detached step writes a heartbeat and markers; a reader
age-checks the heartbeat from files and reports a killed step within one cycle."""

from __future__ import annotations

import contextlib
import json
import os
import signal
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from helpers import make_profile, report, wait_exit, wait_for

from knowledgeharness.clock import FixedClock, SystemClock
from knowledgeharness.records import RecordStore
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.runs import (
    DetachedRun,
    RunFiles,
    RunLog,
    RunReader,
    request_stop,
    start_detached,
)
from knowledgeharness.runtime.stores import append_record, read_data
from knowledgeharness.scoring import Rate
from knowledgeharness.store import verify

STEP = Path(__file__).with_name("rt_step.py")
SLEEP = [sys.executable, "-c", "import time; time.sleep(120)"]
KILL = getattr(signal, "SIGKILL", signal.SIGTERM)


def _kill(profile: InstallationProfile, run: DetachedRun) -> None:
    """Kill the worker first (so it cannot write a marker), then the step it started."""
    child = RunFiles(profile, run.run_id).read_progress().get("child_pid")
    run.popen.kill()
    run.popen.wait(timeout=30)
    if child:
        with contextlib.suppress(OSError):
            os.kill(int(child), KILL)


def _started(profile: InstallationProfile, run: DetachedRun) -> None:
    files = RunFiles(profile, run.run_id)
    wait_for(
        lambda: files.read_heartbeat() is not None and bool(files.read_progress().get("child_pid")),
        what="the first heartbeat and the step's pid",
    )


def test_a_live_step_is_not_reported_stale(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)
    run = start_detached(profile, SLEEP, clock=SystemClock())
    try:
        _started(profile, run)
        reader = RunReader(profile, SystemClock())
        statuses = {s.run_id: s for s in reader.scan()}
        assert statuses[run.run_id].state == "RUNNING"
        assert statuses[run.run_id].stale is False
        assert not RunFiles(profile, run.run_id).marker("DONE")
    finally:
        request_stop(profile, run.run_id)
        wait_exit(run.popen)
    report("T-KH-33 live step not reported stale", Rate(1, 1))


def test_the_heartbeat_keeps_moving_while_the_step_lives(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)
    run = start_detached(profile, SLEEP, clock=SystemClock())
    try:
        _started(profile, run)
        files = RunFiles(profile, run.run_id)
        first = files.read_heartbeat()
        assert first is not None
        wait_for(lambda: (files.read_heartbeat() or first) > first, what="a later heartbeat")
    finally:
        request_stop(profile, run.run_id)
        wait_exit(run.popen)


def test_a_finished_step_shows_done_and_a_failed_one_shows_failed(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)
    ok = start_detached(profile, [sys.executable, "-c", "pass"], clock=SystemClock())
    bad = start_detached(
        profile, [sys.executable, "-c", "raise SystemExit(3)"], clock=SystemClock()
    )
    wait_exit(ok.popen)
    wait_exit(bad.popen)
    log = RunLog(profile, SystemClock())
    assert RunFiles(profile, ok.run_id).marker("DONE")
    assert not RunFiles(profile, ok.run_id).marker("FAILED")
    assert log.current(ok.run_id)["state"] == "DONE"  # type: ignore[index]
    assert RunFiles(profile, bad.run_id).marker("FAILED")
    assert not RunFiles(profile, bad.run_id).marker("DONE")
    assert log.current(bad.run_id)["state"] == "FAILED:exit-3"  # type: ignore[index]
    by_id = {s.run_id: s for s in RunReader(profile, SystemClock()).scan()}
    assert by_id[ok.run_id].state == "DONE" and by_id[bad.run_id].state == "FAILED:exit-3"


def test_a_stop_marker_stops_the_step(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)
    run = start_detached(profile, SLEEP, clock=SystemClock())
    _started(profile, run)
    request_stop(profile, run.run_id)
    wait_exit(run.popen)
    assert RunFiles(profile, run.run_id).marker("STOP")
    assert RunLog(profile, SystemClock()).current(run.run_id)["state"] == "STOPPED"  # type: ignore[index]


def test_a_killed_step_is_reported_within_one_reader_cycle(tmp_path: Path) -> None:
    profile = make_profile(tmp_path)  # heartbeat 0.2 s: the reader cycle; stale after 1.0 s
    cycle, stale = profile.numbers.heartbeat_s, profile.numbers.stale_s
    run = start_detached(profile, SLEEP, clock=SystemClock())
    _started(profile, run)
    _kill(profile, run)

    last = RunFiles(profile, run.run_id).read_heartbeat()
    assert last is not None
    clock = FixedClock(last)
    reader = RunReader(profile, clock)
    # Just inside the limit: not yet stale.
    clock.set(last + timedelta(seconds=stale - 0.01))
    assert {s.run_id: s.stale for s in reader.scan()}[run.run_id] is False
    # The reader runs once per cycle. The first run after the limit must report it.
    first_report = None
    now = last
    for _ in range(int((stale + 5 * cycle) / cycle)):
        now += timedelta(seconds=cycle)
        clock.set(now)
        if {s.run_id: s.stale for s in reader.scan()}[run.run_id]:
            first_report = (now - last).total_seconds()
            break
    assert first_report is not None, "a killed step was never reported"
    assert stale < first_report <= stale + cycle + 1e-6
    assert not RunFiles(profile, run.run_id).marker("DONE")
    assert RunReader(profile, clock).repair()[0].state == "STALE"
    assert RunLog(profile, clock).current(run.run_id)["state"] == "STALE"  # type: ignore[index]
    report("T-KH-33 killed step reported within one cycle", Rate(1, 1))


def test_staleness_comes_from_the_heartbeat_file_never_from_a_process_query(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    log = RunLog(profile, clock)
    run_id = log.start(trigger="manual", command=("x",))
    files = RunFiles(profile, run_id)
    files.write_heartbeat(clock.now(), step="s1")
    files.write_progress({"worker_pid": os.getpid(), "child_pid": os.getpid()})  # alive
    clock.advance(timedelta(seconds=profile.numbers.stale_s + 1))
    (status,) = RunReader(profile, clock).scan()
    assert status.stale and status.last_step == "s1"
    # and with the process "dead" but the heartbeat fresh: still running
    files.write_progress({"worker_pid": 2**22 - 3, "child_pid": 2**22 - 3})
    files.write_heartbeat(clock.now(), step="s2")
    (status,) = RunReader(profile, clock).scan()
    assert not status.stale and status.state == "RUNNING"


def test_a_run_that_never_wrote_a_heartbeat_goes_stale_from_its_start(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    RunLog(profile, clock).start(trigger="manual", command=("x",))
    clock.advance(timedelta(seconds=profile.numbers.stale_s + 1))
    assert RunReader(profile, clock).scan()[0].stale


def test_a_marker_outranks_a_record_that_still_says_running(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    run_id = RunLog(profile, clock).start(trigger="manual", command=("x",))
    RunFiles(profile, run_id).write_marker("DONE")  # the worker died between marker and record
    clock.advance(timedelta(seconds=profile.numbers.stale_s * 3))
    (status,) = RunReader(profile, clock).scan()
    assert status.state == "DONE" and not status.stale


@pytest.mark.parametrize(
    "point, pause_at, torn",
    [
        ("before the first write", 0, False),
        ("between two writes", 2, False),
        ("during a write", 2, True),
    ],
)
def test_f1_killed_at_three_points_then_resumed(
    tmp_path: Path, point: str, pause_at: int, torn: bool
) -> None:
    profile = make_profile(tmp_path)
    store = profile.path("steps", "ledger.jsonl")
    sig = tmp_path / "signal"
    argv = [sys.executable, str(STEP), str(store), str(sig), "--pause-at", str(pause_at)]
    if torn:
        argv.append("--torn")
    run = start_detached(
        profile, argv, clock=SystemClock(), declared_writes=("steps/ledger.jsonl",)
    )
    wait_for(sig.exists, what="the step to reach its pause point")
    _kill(profile, run)

    last = RunFiles(profile, run.run_id).read_heartbeat()
    assert last is not None
    clock = FixedClock(
        last + timedelta(seconds=profile.numbers.stale_s + profile.numbers.heartbeat_s)
    )
    reader = RunReader(profile, clock)
    statuses = {s.run_id: s for s in reader.scan()}
    assert statuses[run.run_id].stale
    assert not RunFiles(profile, run.run_id).marker("DONE")
    repaired = reader.repair()
    assert [s.state for s in repaired] == ["STALE"]

    # completed writes are kept; a torn tail is quarantined, not discarded
    kept = [r.data for r in RecordStore(store).records() if r.kind == "record"]
    assert kept == [{"i": i} for i in range(pause_at)], point
    if torn:
        assert list(store.parent.glob("ledger.jsonl.torn-*")), "the torn fragment was not kept"

    # the rerun resumes and the final ledger equals the uninterrupted one
    again = start_detached(
        profile, [sys.executable, str(STEP), str(store), str(sig)], clock=SystemClock()
    )
    assert wait_exit(again.popen) == 0
    final = [r.data for r in RecordStore(store).records() if r.kind == "record"]
    assert final == [{"i": i} for i in range(5)]
    assert verify(store).ok
    report(f"F1 {point}", Rate(1, 1))


def test_a_torn_run_log_is_recovered_before_the_next_append(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    runs = profile.path("runs.jsonl")
    append_record(runs, {"kind": "note", "n": 1}, clock=clock)
    with runs.open("ab") as fh:
        fh.write(b'{"seq":1,"ts"')  # a worker killed in the middle of its write
    append_record(runs, {"kind": "note", "n": 2}, clock=clock)
    assert [d["n"] for d in read_data(runs, "note")] == [1, 2]
    assert list(runs.parent.glob("runs.jsonl.torn-*"))
    assert verify(runs).ok


def test_the_run_record_carries_its_provenance(tmp_path: Path, clock: FixedClock) -> None:
    profile = make_profile(tmp_path)
    run_id = RunLog(profile, clock).start(job_id="j", trigger="schedule", command=("a", "b"))
    rec = RunLog(profile, clock).current(run_id)
    assert rec is not None
    assert rec["kind"] == "run" and rec["run_id"] == run_id and rec["job_id"] == "j"
    assert rec["trigger"] == "schedule" and rec["state"] == "RUNNING"
    assert rec["component"] == "RUN" and rec["harness_version"]
    assert json.dumps(rec)  # plain JSON
