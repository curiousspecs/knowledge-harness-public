"""Run Supervisor (KH-33, KH-39): detached steps, heartbeat, markers, and the reader that finds a
dead step.

Files, under `<data root>/run/`, all named by the run id:
  `<run_id>.heartbeat`  one JSON object, replaced whole each cycle: `{"ts": ..., "step": ...}`
  `<run_id>.progress`   the worker's and the step's process ids
  `<run_id>.DONE` / `.FAILED` / `.STOP`  markers: finished, failed (the file holds the reason),
                        a stop the owner asked for
  `<run_id>.log`        the step's output

The reader decides from these files and from `runs.jsonl` alone, never from asking the operating
system whether a process exists: a step whose heartbeat is older than `numbers.stale_s` is STALE
whatever its process is doing. Run records (`kind: run`) are appended, never edited; the current
state of a run is its last record, and each later record names the one it supersedes.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.records import ChainBreakError, RecordStore
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.stores import append_record, read_rows, stamp
from knowledgeharness.store import KH_SYNC_DENY_FRAGMENTS

TERMINAL = ("DONE", "STOPPED", "STALE")


def _is_terminal(state: str) -> bool:
    return state in TERMINAL or state.startswith("FAILED")


class RunFiles:
    """The files of one run."""

    def __init__(self, profile: InstallationProfile, run_id: str) -> None:
        self.dir = profile.path("run")
        self.run_id = run_id

    def _p(self, suffix: str) -> Path:
        return self.dir / f"{self.run_id}.{suffix}"

    def _write_atomic(self, path: Path, text: str) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        for attempt in range(50):  # Windows refuses a rename over a file another process has open
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == 49:
                    raise
                time.sleep(0.02)

    def _read_json(self, path: Path) -> dict[str, Any]:
        for _ in range(20):
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return {}
            except (json.JSONDecodeError, PermissionError, OSError):
                time.sleep(0.01)
                continue
            return obj if isinstance(obj, dict) else {}
        return {}

    def write_heartbeat(self, now: datetime, step: str | None = None) -> None:
        self._write_atomic(self._p("heartbeat"), json.dumps({"ts": now.isoformat(), "step": step}))

    def read_heartbeat_info(self) -> dict[str, Any]:
        return self._read_json(self._p("heartbeat"))

    def read_heartbeat(self) -> datetime | None:
        ts = self.read_heartbeat_info().get("ts")
        return datetime.fromisoformat(ts) if isinstance(ts, str) else None

    def write_progress(self, update: dict[str, Any]) -> None:
        merged = {**self.read_progress(), **update}
        self._write_atomic(self._p("progress"), json.dumps(merged))

    def read_progress(self) -> dict[str, Any]:
        return self._read_json(self._p("progress"))

    def write_marker(self, name: str, text: str = "") -> None:
        self._write_atomic(self._p(name), text)

    def marker(self, name: str) -> bool:
        return self._p(name).exists()

    def marker_text(self, name: str) -> str:
        try:
            return self._p(name).read_text(encoding="utf-8")
        except OSError:
            return ""

    @property
    def log_path(self) -> Path:
        return self._p("log")


class RunLog:
    """`kind: run` records in `runs.jsonl`."""

    def __init__(self, profile: InstallationProfile, clock: Clock) -> None:
        self._profile = profile
        self._clock = clock
        self.path = profile.path("runs.jsonl")

    def start(
        self,
        *,
        job_id: str | None = None,
        trigger: str = "manual",
        command: Sequence[str] = (),
        inputs: Sequence[str] = (),
        declared_writes: Sequence[str] = (),
        run_id: str | None = None,
    ) -> str:
        run_id = run_id or new_id("run", self._clock)
        append_record(
            self.path,
            stamp(
                "RUN",
                {
                    "kind": "run",
                    "run_id": run_id,
                    "job_id": job_id,
                    "trigger": trigger,
                    "command": list(command),
                    "inputs": list(inputs),
                    "started": self._clock.now().isoformat(),
                    "state": "RUNNING",
                    "last_step": None,
                    "outputs": [],
                    "seat": "local",
                    "organ": None,
                    "declared_writes": list(declared_writes),
                    "reason": None,
                    "supersedes": None,
                },
            ),
            clock=self._clock,
        )
        return run_id

    def finish(
        self, run_id: str, state: str, reason: str | None = None, outputs: Sequence[str] = ()
    ) -> None:
        """Append the run's new state. A run that does not exist cannot be finished."""
        rows = [(seq, d) for seq, d in read_rows(self.path, "run") if d["run_id"] == run_id]
        if not rows:
            raise KeyError(f"no run record for {run_id}")
        seq, last = rows[-1]
        append_record(
            self.path,
            {
                **last,
                "state": state,
                "reason": reason,
                "outputs": list(outputs) or last.get("outputs", []),
                "supersedes": seq,
            },
            clock=self._clock,
        )

    def history(self, run_id: str) -> list[dict[str, Any]]:
        return [d for _s, d in read_rows(self.path, "run") if d["run_id"] == run_id]

    def current(self, run_id: str) -> dict[str, Any] | None:
        rows = self.history(run_id)
        return rows[-1] if rows else None

    def all(self) -> dict[str, dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = {}
        for _s, d in read_rows(self.path, "run"):
            latest[str(d["run_id"])] = d
        return latest


@dataclass(frozen=True)
class DetachedRun:
    run_id: str
    popen: subprocess.Popen[bytes]


def start_detached(
    profile: InstallationProfile,
    command: Sequence[str],
    *,
    clock: Clock,
    job_id: str | None = None,
    trigger: str = "manual",
    declared_writes: Sequence[str] = (),
    run_id: str | None = None,
    inputs: Sequence[str] = (),
) -> DetachedRun:
    """Record the run, then start the worker that runs `command` and keeps its heartbeat.

    The run record exists before the worker does, so a worker killed before its first write is
    still a run the reader can find."""
    log = RunLog(profile, clock)
    run_id = log.start(
        job_id=job_id,
        trigger=trigger,
        command=command,
        inputs=inputs,
        declared_writes=declared_writes,
        run_id=run_id,
    )
    files = RunFiles(profile, run_id)
    files.dir.mkdir(parents=True, exist_ok=True)
    argv = [
        sys.executable,
        "-m",
        "knowledgeharness.runtime.worker",
        "--data-root",
        str(profile.data_root),
        "--run-id",
        run_id,
        "--heartbeat-s",
        str(profile.numbers.heartbeat_s),
        "--",
        *command,
    ]
    kwargs: dict[str, Any] = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )
    else:
        kwargs["start_new_session"] = True
    with (files.dir / f"{run_id}.worker.log").open("wb") as out:
        try:
            popen = subprocess.Popen(
                argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, **kwargs
            )
        except OSError as exc:
            log.finish(run_id, "FAILED:start", reason=str(exc))
            raise
    return DetachedRun(run_id, popen)


def request_stop(profile: InstallationProfile, run_id: str) -> None:
    """Ask a run to stop: the STOP marker. The worker ends the step and records STOPPED."""
    RunFiles(profile, run_id).write_marker("STOP")


@dataclass(frozen=True)
class RunStatus:
    run_id: str
    job_id: str | None
    recorded_state: str
    state: str  # what the files say now
    stale: bool
    heartbeat_age_s: float | None
    last_step: str | None
    markers: tuple[str, ...]


def _is_stale(age_s: float, stale_after_s: float) -> bool:
    """A step with no heartbeat for longer than `stale_after_s` is dead."""
    return age_s > stale_after_s


class RunReader:
    def __init__(self, profile: InstallationProfile, clock: Clock) -> None:
        self._profile = profile
        self._clock = clock

    def scan(self) -> list[RunStatus]:
        now = self._clock.now()
        out: list[RunStatus] = []
        for run_id, rec in RunLog(self._profile, self._clock).all().items():
            recorded = str(rec["state"])
            files = RunFiles(self._profile, run_id)
            markers = tuple(m for m in ("DONE", "FAILED", "STOP") if files.marker(m))
            info = files.read_heartbeat_info()
            beat = files.read_heartbeat()
            step = info.get("step") if isinstance(info.get("step"), str) else None
            age: float | None = None
            state, stale = recorded, False
            if not _is_terminal(recorded):
                since = beat or datetime.fromisoformat(str(rec["started"]))
                age = (now - since).total_seconds()
                dead = _is_stale(age, self._profile.numbers.stale_s)
                if "DONE" in markers:
                    state = "DONE"
                elif "FAILED" in markers:
                    state = "FAILED:marker"
                elif dead:
                    stale = True
                    state = "STOPPED" if "STOP" in markers else "STALE"
                    stale = state == "STALE"
            elif recorded == "STALE":
                stale = True
            out.append(
                RunStatus(run_id, rec.get("job_id"), recorded, state, stale, age, step, markers)
            )
        return out

    def repair(self) -> list[RunStatus]:
        """For each run found stale and still recorded RUNNING: keep its torn write (a quarantine
        file, not a discard) in every store it declared, and record STALE. Returns what it did."""
        log = RunLog(self._profile, self._clock)
        repaired: list[RunStatus] = []
        for status in self.scan():
            if not status.stale or status.recorded_state != "RUNNING":
                continue
            rec = log.current(status.run_id) or {}
            for rel in rec.get("declared_writes", []):
                target = self._profile.path(*str(rel).split("/"))
                if target.suffix == ".jsonl" and target.exists():
                    # damage that is not a torn tail is left for the owner to see
                    with contextlib.suppress(ChainBreakError):
                        RecordStore(
                            target, deny_fragments=KH_SYNC_DENY_FRAGMENTS, clock=self._clock.now
                        ).recover()
            age = int(status.heartbeat_age_s or 0)
            log.finish(status.run_id, "STALE", reason=f"no heartbeat for {age} s")
            repaired.append(status)
        return repaired
