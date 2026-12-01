"""T-KH-34 (KH-34) and fault F6: scheduled jobs survive a restart; a missed job runs once
inside its cutoff and is reported skipped outside it; never neither. Injected clock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from helpers import make_profile, report

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.profile import InstallationProfile, Numbers
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.schedule import JobDef, Scheduler
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate

TZ = timezone(timedelta(hours=10))


def at(day: int, hh: int, mm: int = 0, ss: int = 0) -> datetime:
    """Local (+10:00) time on 2026-11-<day>."""
    return datetime(2026, 11, day, hh, mm, ss, tzinfo=TZ)


class Starts:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, job: JobDef, run_id: str, trigger: str) -> None:
        self.calls.append((job.id, run_id, trigger))


DAILY = JobDef(id="daily", command=("echo", "d"), at="09:00")
CLOCK_TIED = JobDef(id="tied", command=("echo", "t"), at="09:00", clock_tied=True)


def setup(
    tmp_path: Path, jobs: tuple[JobDef, ...], start_at: datetime
) -> tuple[InstallationProfile, FixedClock, Starts, Scheduler]:
    profile = make_profile(tmp_path, timezone="UTC+10:00", numbers=Numbers())
    clock = FixedClock(start_at)
    starts = Starts()
    sched = Scheduler(profile, jobs, clock=clock, start=starts)
    sched.run_due()  # first look: registers the jobs; nothing before now is owed
    return profile, clock, starts, sched


def events(profile: InstallationProfile) -> list[dict[str, object]]:
    return read_data(profile.path("runs.jsonl"), "schedule_event")


def test_a_job_on_time_runs_once_and_is_not_rerun(tmp_path: Path) -> None:
    profile, clock, starts, sched = setup(tmp_path, (DAILY,), at(14, 8, 0))
    assert starts.calls == []
    clock.set(at(14, 9, 0, 30))
    (out,) = sched.run_due()
    assert out.outcome == "ran" and out.job_id == "daily"
    assert len(starts.calls) == 1 and starts.calls[0][2] == "schedule"
    clock.set(at(14, 9, 5))
    assert sched.run_due() == []  # already ran: not again
    clock.set(at(14, 23, 0))
    assert sched.run_due() == []
    assert len(starts.calls) == 1
    (ev,) = [e for e in events(profile) if e["outcome"] != "registered"]
    assert ev["missed_count"] == 0 and ev["due_at"] == at(14, 9).astimezone(UTC).isoformat()


def test_stopped_across_its_time_and_restarted_inside_the_cutoff_runs_the_job(
    tmp_path: Path,
) -> None:
    _profile, clock, starts, sched = setup(tmp_path, (DAILY,), at(14, 8, 0))
    clock.set(at(14, 20, 0))  # the scheduler was stopped across 09:00; daily cutoff is 24 h
    (out,) = sched.run_due()
    assert out.outcome == "caught-up" and out.missed_count == 0
    assert [c[2] for c in starts.calls] == ["catchup"]
    assert sched.run_due() == []


def test_restarted_outside_the_cutoff_the_job_is_reported_skipped_and_does_not_run(
    tmp_path: Path,
) -> None:
    profile, clock, starts, sched = setup(tmp_path, (CLOCK_TIED,), at(14, 8, 0))
    clock.set(at(14, 11, 30))  # clock-tied cutoff is 2 h: 09:00 + 2 h = 11:00
    (out,) = sched.run_due()
    assert out.outcome == "skipped-past-cutoff" and out.missed_count == 1
    assert starts.calls == []
    (ev,) = [e for e in events(profile) if e["outcome"] == "skipped-past-cutoff"]
    assert ev["missed_times"] == [at(14, 9).astimezone(UTC).isoformat()]
    assert sched.run_due() == []  # reported once


def test_inside_two_hours_a_clock_tied_job_still_runs(tmp_path: Path) -> None:
    _, clock, starts, sched = setup(tmp_path, (CLOCK_TIED,), at(14, 8, 0))
    clock.set(at(14, 10, 59))
    (out,) = sched.run_due()
    assert out.outcome == "caught-up" and len(starts.calls) == 1


def test_several_missed_days_run_once_and_count_the_rest(tmp_path: Path) -> None:
    profile, clock, starts, sched = setup(tmp_path, (DAILY,), at(14, 8, 0))
    clock.set(at(17, 10, 0))  # missed 14th, 15th, 16th and 17th at 09:00; the 17th is inside
    (out,) = sched.run_due()
    assert out.outcome == "caught-up" and out.missed_count == 3
    assert len(starts.calls) == 1
    (ev,) = [e for e in events(profile) if e["outcome"] == "caught-up"]
    assert ev["missed_times"] == [at(d, 9).astimezone(UTC).isoformat() for d in (14, 15, 16)]


def test_several_missed_days_all_outside_the_cutoff_are_all_reported(tmp_path: Path) -> None:
    _profile, clock, starts, sched = setup(tmp_path, (CLOCK_TIED,), at(14, 8, 0))
    clock.set(at(17, 14, 0))
    (out,) = sched.run_due()
    assert out.outcome == "skipped-past-cutoff" and out.missed_count == 4
    assert starts.calls == []


def test_a_restarted_scheduler_decides_the_same(tmp_path: Path) -> None:
    profile, clock, starts, sched = setup(tmp_path, (DAILY, CLOCK_TIED), at(14, 8, 0))
    clock.set(at(14, 9, 0, 10))
    assert {o.job_id for o in sched.run_due()} == {"daily", "tied"}
    # the process ends; a new one starts with the same files and a later clock
    fresh = Scheduler(profile, (DAILY, CLOCK_TIED), clock=clock, start=starts)
    assert fresh.run_due() == []
    clock.set(at(15, 9, 0, 10))
    assert {o.job_id for o in fresh.run_due()} == {"daily", "tied"}
    assert len(starts.calls) == 4


def test_every_due_time_is_run_or_reported_never_neither(tmp_path: Path) -> None:
    jobs = (DAILY, CLOCK_TIED, JobDef(id="every3", command=("e",), at="06:30", every_days=3))
    profile, clock, starts, sched = setup(tmp_path, jobs, at(10, 0, 0))
    jumps = [
        timedelta(hours=1), timedelta(hours=30), timedelta(minutes=3), timedelta(days=4),
        timedelta(hours=2, minutes=59), timedelta(days=9, hours=5), timedelta(minutes=1),
        timedelta(hours=26),
    ]  # fmt: skip
    for jump in jumps:
        clock.advance(jump)
        sched.run_due()
    evs = [e for e in events(profile) if e["outcome"] != "registered"]
    for job in jobs:
        owed = job.occurrences(at(10, 0, 0), clock.now(), TZ)
        accounted: list[str] = []
        for e in evs:
            if e["job_id"] == job.id:
                if (
                    e["outcome"] != "skipped-past-cutoff"
                ):  # a skip lists its due time in missed_times
                    accounted.append(str(e["due_at"]))
                accounted += [str(t) for t in e["missed_times"]]  # type: ignore[attr-defined]
        assert sorted(accounted) == sorted(o.astimezone(UTC).isoformat() for o in owed), job.id
    ran = sum(1 for e in evs if e["outcome"] in ("ran", "caught-up"))
    assert len(starts.calls) == ran
    report("T-KH-34 each due time run or reported", Rate(len(evs), len(evs)))


def test_f6_the_clock_jumps_across_midnight_and_across_a_scheduled_time(tmp_path: Path) -> None:
    job = JobDef(id="late", command=("x",), at="23:55", clock_tied=True)
    profile, clock, _starts, sched = setup(tmp_path, (job,), at(14, 23, 50))
    clock.set(at(15, 0, 10))  # asleep across 23:55 and across midnight
    (out,) = sched.run_due()
    assert out.outcome == "caught-up"
    (ev,) = [e for e in events(profile) if e["outcome"] == "caught-up"]
    assert ev["due_at"] == at(14, 23, 55).astimezone(UTC).isoformat()  # dated by what was due
    clock.set(at(15, 23, 56))
    (out,) = sched.run_due()
    assert out.outcome == "ran"


def test_the_time_of_day_is_read_in_the_profile_zone(tmp_path: Path) -> None:
    _profile, clock, _starts, sched = setup(
        tmp_path, (DAILY,), datetime(2026, 11, 13, 22, 0, tzinfo=UTC)
    )
    # 09:00 at +10:00 on the 14th is 23:00Z on the 13th
    clock.set(datetime(2026, 11, 13, 23, 0, 20, tzinfo=UTC))
    (out,) = sched.run_due()
    assert out.outcome == "ran"


def test_a_start_that_fails_is_recorded_not_lost(tmp_path: Path) -> None:
    profile = make_profile(tmp_path, timezone="UTC+10:00", numbers=Numbers())
    clock = FixedClock(at(14, 8, 0))

    def boom(job: JobDef, run_id: str, trigger: str) -> None:
        raise OSError("cannot start")

    sched = Scheduler(profile, (DAILY,), clock=clock, start=boom)
    sched.run_due()
    clock.set(at(14, 9, 0, 5))
    (out,) = sched.run_due()
    assert out.outcome == "ran" and out.start_error == "cannot start"
    rec = RunLog(profile, clock).current(out.run_id)
    assert rec is not None and rec["state"] == "FAILED:start"
    assert sched.run_due() == []  # not retried in a loop


def test_the_job_table_lists_the_next_due_time(tmp_path: Path) -> None:
    _profile, clock, _starts, sched = setup(tmp_path, (DAILY, CLOCK_TIED), at(14, 10, 0))
    rows = {r.job_id: r for r in sched.table()}
    assert rows["daily"].next_due == at(15, 9).astimezone(UTC)
    assert rows["daily"].cutoff_s == 24 * 3600 and rows["tied"].cutoff_s == 2 * 3600
    clock.set(at(15, 9, 0, 5))
    sched.run_due()
    assert {r.job_id: r.next_due for r in sched.table()}["daily"] == at(16, 9).astimezone(UTC)
    assert {r.job_id: r.last_outcome for r in sched.table()}["daily"] == "ran"


def test_a_job_can_set_its_own_cutoff(tmp_path: Path) -> None:
    job = JobDef(id="short", command=("x",), at="09:00", cutoff_s=600)
    _profile, clock, _starts, sched = setup(tmp_path, (job,), at(14, 8, 0))
    clock.set(at(14, 9, 11))
    assert sched.run_due()[0].outcome == "skipped-past-cutoff"


def test_job_times_are_validated() -> None:
    with pytest.raises(ValueError):
        JobDef(id="x", command=("x",), at="25:00")
    with pytest.raises(ValueError):
        JobDef(id="x", command=("x",), at="09:00", every_days=0)
    with pytest.raises(ValueError):
        JobDef(id="x", command=(), at="09:00")
