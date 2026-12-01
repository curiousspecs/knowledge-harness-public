"""Stand-downs (KH-35 as amended): a source the harness cannot use (an expired login, an
unreachable connector) is surfaced the same local day, as a file.

`check(source, probe)` calls a credential probe. A probe that says the credential is not valid,
or raises, is a stand-down: a `stand_down` record in `runs.jsonl` and a notice file for that
source dated the local day of the check. One notice per source per day; the `streak` counts
consecutive days with a notice and `since` stays at the first failure. A probe that passes after
a stand-down writes `stand_down_cleared` and ends the streak. The probes here are stubs: nothing
is sent anywhere.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from knowledgeharness.clock import Clock
from knowledgeharness.runtime.notices import Notice, Notifier
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record, read_data, stamp


@dataclass(frozen=True)
class CredentialStatus:
    valid: bool
    detail: str


@dataclass(frozen=True)
class StandDownResult:
    source: str
    cause: str
    since: str
    streak: int
    notice_file: str
    channel_error: str | None


def _probe_failed(status: CredentialStatus) -> bool:
    return not status.valid


class StandDownMonitor:
    def __init__(self, profile: InstallationProfile, notifier: Notifier, clock: Clock) -> None:
        self._profile = profile
        self._notifier = notifier
        self._clock = clock
        self._store = profile.path("runs.jsonl")

    def _open_stand_down(self, source: str) -> dict[str, object] | None:
        """The latest stand-down record for the source, unless a clearance came after it."""
        latest: dict[str, object] | None = None
        for rec in read_data(self._store):
            if rec.get("source") != source:
                continue
            if rec.get("kind") == "stand_down":
                latest = rec
            elif rec.get("kind") == "stand_down_cleared":
                latest = None
        return latest

    def check(self, source: str, probe: Callable[[], CredentialStatus]) -> StandDownResult | None:
        now = self._clock.now()
        try:
            status = probe()
            failed, cause = _probe_failed(status), status.detail
        except Exception as exc:  # a probe that cannot answer is not a pass
            failed, cause = True, f"the credential check failed: {exc}"
        previous = self._open_stand_down(source)
        if not failed:
            if previous is not None:
                append_record(
                    self._store,
                    stamp(
                        "RUN",
                        {
                            "kind": "stand_down_cleared",
                            "source": source,
                            "run_id": self._run_id(),
                            "at": now.isoformat(),
                        },
                    ),
                    clock=self._clock,
                )
            return None

        today = self._profile.local_date(now)
        if previous is not None:
            told = date.fromisoformat(str(previous["notice_day"]))
            if told == today:
                return None  # already told today
            streak = int(previous["streak"]) + 1  # type: ignore[call-overload]
            since = str(previous["since"])
        else:
            streak, since = 1, now.isoformat()
        body = (
            f"STAND-DOWN: {source} cannot be used.\n"
            f"Cause: {cause}\n"
            f"Since: {since}\n"
            f"Noticed: {now.isoformat()} (local day {today.isoformat()})\n"
            f"Consecutive days: {streak}\n"
            "Nothing was read from or written to this source while it is unavailable. "
            "Fix the login or the connection; the next check clears this.\n"
        )
        receipt = self._notifier.send(Notice(source, "stand-down", today, body))
        rel = receipt.file.relative_to(self._profile.data_root).as_posix()
        append_record(
            self._store,
            stamp(
                "RUN",
                {
                    "kind": "stand_down",
                    "run_id": self._run_id(),
                    "cause": cause,
                    "source": source,
                    "since": since,
                    "notice": {"file": rel, "channel": receipt.channel},
                    "notice_day": today.isoformat(),
                    "streak": streak,
                },
            ),
            clock=self._clock,
        )
        return StandDownResult(source, cause, since, streak, rel, receipt.channel_error)

    def _run_id(self) -> str:
        """Every record names a run (data model section 1); a stand-down check is a run."""
        log = RunLog(self._profile, self._clock)
        run_id = log.start(trigger="manual", command=("stand-down-check",))
        log.finish(run_id, "DONE")
        return run_id
