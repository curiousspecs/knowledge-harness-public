"""The job table and catch-up rule (KH-34, RUN).

Jobs are data: an id, a command, a time of day, how often, a cutoff. The scheduler is stateless
between runs: the last thing it did for each job is in `runs.jsonl` as `schedule_event` records,
so a restart decides exactly as an uninterrupted scheduler would. Each time it looks, every due
time since the last look is accounted for once:

- the latest due time inside its cutoff: the job runs once, `ran` if it was started on time,
  `caught-up` if late; earlier missed times are counted in `missed_times`;
- the latest due time outside its cutoff: the job does not run; one `skipped-past-cutoff` event
  records every missed time. A due time is never neither run nor reported.

A job's time of day is read in the profile's zone. `every_days` counts from a fixed Monday
(1970-01-05) so `every_days = 7` is a weekly job on Mondays. The OS scheduler only has to call
`kh schedule run-due` often enough (once a minute is plenty); the table here decides what runs.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.runtime.profile import InstallationProfile, Numbers
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record, read_data, stamp

_ANCHOR = date(1970, 1, 5)  # a Monday

Starter = Callable[["JobDef", str, str], None]  # (job, run_id, trigger)


@dataclass(frozen=True)
class JobDef:
    id: str
    command: tuple[str, ...]
    at: str  # "HH:MM", in the profile's zone
    every_days: int = 1
    clock_tied: bool = False  # tied to a clock time: the short cutoff (D15)
    cutoff_s: float | None = None
    declared_writes: tuple[str, ...] = ()  # paths under the data root the job may write

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("a job needs an id")
        if not self.command:
            raise ValueError(f"job {self.id!r}: no command")
        if self.every_days < 1:
            raise ValueError(f"job {self.id!r}: every_days must be at least 1")
        try:
            hh, mm = self.at.split(":")
            time(int(hh), int(mm))
        except ValueError as exc:
            raise ValueError(f"job {self.id!r}: at must be HH:MM, got {self.at!r}") from exc

    @property
    def time_of_day(self) -> time:
        hh, mm = self.at.split(":")
        return time(int(hh), int(mm))

    def cutoff(self, numbers: Numbers) -> float:
        if self.cutoff_s is not None:
            return self.cutoff_s
        return numbers.cutoff_clock_s if self.clock_tied else numbers.cutoff_daily_s

    def occurrences(self, after: datetime, upto: datetime, tz: tzinfo) -> list[datetime]:
        """Due times in (after, upto], in zone `tz`, oldest first."""
        first = after.astimezone(tz).date() - timedelta(days=1)
        last = upto.astimezone(tz).date() + timedelta(days=1)
        out: list[datetime] = []
        day = first
        while day <= last:
            if (day - _ANCHOR).days % self.every_days == 0:
                due = datetime.combine(day, self.time_of_day, tzinfo=tz)
                if after < due <= upto:
                    out.append(due)
            day += timedelta(days=1)
        return out


@dataclass(frozen=True)
class Decision:
    outcome: str  # ran | caught-up | skipped-past-cutoff
    due: datetime  # the latest due time
    earlier: tuple[datetime, ...]  # earlier missed due times, not run


def _decide(
    occurrences: Sequence[datetime], now: datetime, cutoff_s: float, on_time_s: float
) -> Decision | None:
    """What to do about the due times since the last look. None: nothing is owed."""
    if not occurrences:
        return None
    latest = occurrences[-1]
    late = (now - latest).total_seconds()
    if late > cutoff_s:
        return Decision("skipped-past-cutoff", latest, tuple(occurrences[:-1]))
    return Decision("ran" if late <= on_time_s else "caught-up", latest, tuple(occurrences[:-1]))


@dataclass(frozen=True)
class ScheduleOutcome:
    job_id: str
    outcome: str
    due_at: datetime
    missed_count: int
    run_id: str | None = None
    start_error: str | None = None


@dataclass(frozen=True)
class JobRow:
    job_id: str
    next_due: datetime
    cutoff_s: float
    last_outcome: str | None
    last_due: datetime | None


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat()


class Scheduler:
    def __init__(
        self,
        profile: InstallationProfile,
        jobs: Sequence[JobDef],
        *,
        clock: Clock,
        start: Starter,
    ) -> None:
        self._profile = profile
        self._jobs = tuple(jobs)
        self._clock = clock
        self._start = start
        self._store = profile.path("runs.jsonl")

    def _events(self) -> dict[str, list[dict[str, object]]]:
        by_job: dict[str, list[dict[str, object]]] = {}
        for ev in read_data(self._store, "schedule_event"):
            by_job.setdefault(str(ev["job_id"]), []).append(ev)
        return by_job

    @staticmethod
    def _baseline(events: list[dict[str, object]] | None) -> datetime | None:
        if not events:
            return None
        return datetime.fromisoformat(str(events[-1]["due_at"]))

    def _write_event(
        self,
        job: JobDef,
        outcome: str,
        due: datetime,
        *,
        missed: Sequence[datetime] = (),
        missed_count: int = 0,
        run_id: str | None = None,
    ) -> None:
        append_record(
            self._store,
            stamp(
                "RUN",
                {
                    "kind": "schedule_event",
                    "job_id": job.id,
                    "due_at": _iso(due),
                    "outcome": outcome,
                    "missed_count": missed_count,
                    "missed_times": [_iso(t) for t in missed],
                    "run_id": run_id,
                },
            ),
            clock=self._clock,
        )

    def run_due(self) -> list[ScheduleOutcome]:
        now = self._clock.now()
        tz = self._profile.tzinfo
        numbers = self._profile.numbers
        events = self._events()
        done: list[ScheduleOutcome] = []
        for job in self._jobs:
            baseline = self._baseline(events.get(job.id))
            if baseline is None:  # first look: nothing before now is owed
                self._write_event(job, "registered", now)
                continue
            decision = _decide(
                job.occurrences(baseline, now, tz), now, job.cutoff(numbers), numbers.on_time_s
            )
            if decision is None:
                continue
            missed_all = (*decision.earlier, decision.due)
            if decision.outcome == "skipped-past-cutoff":
                self._write_event(
                    job,
                    decision.outcome,
                    decision.due,
                    missed=missed_all,
                    missed_count=len(missed_all),
                )
                done.append(
                    ScheduleOutcome(job.id, decision.outcome, decision.due, len(missed_all))
                )
                continue
            run_id = new_id("run", self._clock)
            self._write_event(
                job,
                decision.outcome,
                decision.due,
                missed=decision.earlier,
                missed_count=len(decision.earlier),
                run_id=run_id,
            )
            error = self._launch(
                job, run_id, "schedule" if decision.outcome == "ran" else "catchup"
            )
            done.append(
                ScheduleOutcome(
                    job.id, decision.outcome, decision.due, len(decision.earlier), run_id, error
                )
            )
        return done

    def _launch(self, job: JobDef, run_id: str, trigger: str) -> str | None:
        try:
            self._start(job, run_id, trigger)
        except Exception as exc:  # the event is already written: record the failure, never lose it
            log = RunLog(self._profile, self._clock)
            if log.current(run_id) is None:
                log.start(run_id=run_id, job_id=job.id, trigger=trigger, command=job.command)
            log.finish(run_id, "FAILED:start", reason=str(exc))
            return str(exc)
        return None

    def table(self) -> list[JobRow]:
        now = self._clock.now()
        tz = self._profile.tzinfo
        events = self._events()
        rows: list[JobRow] = []
        for job in self._jobs:
            evs = events.get(job.id)
            baseline = self._baseline(evs) or now
            upcoming = job.occurrences(baseline, baseline + timedelta(days=job.every_days + 1), tz)
            real = [e for e in (evs or []) if e["outcome"] != "registered"]
            rows.append(
                JobRow(
                    job_id=job.id,
                    next_due=upcoming[0].astimezone(UTC),
                    cutoff_s=job.cutoff(self._profile.numbers),
                    last_outcome=str(real[-1]["outcome"]) if real else None,
                    last_due=datetime.fromisoformat(str(real[-1]["due_at"])) if real else None,
                )
            )
        return rows
