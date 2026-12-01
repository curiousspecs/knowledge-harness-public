"""The detached worker: runs one step, keeps its heartbeat, writes its marker and its record.

`python -m knowledgeharness.runtime.worker --data-root D --run-id R --heartbeat-s S -- COMMAND...`
Started by `start_detached`. If it is killed nothing here runs, which is the point: the stale
heartbeat is how the reader knows.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import threading
from collections.abc import Sequence
from pathlib import Path

from knowledgeharness.clock import SystemClock
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.runs import RunFiles, RunLog


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kh-worker")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--heartbeat-s", type=float, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = [c for i, c in enumerate(args.command) if not (i == 0 and c == "--")]

    clock = SystemClock()
    profile = InstallationProfile(data_root=args.data_root)
    files = RunFiles(profile, args.run_id)
    log = RunLog(profile, clock)

    files.write_heartbeat(clock.now(), step="start")
    try:
        child = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=files.log_path.open("wb"),
            stderr=subprocess.STDOUT,
        )
    except OSError as exc:
        files.write_marker("FAILED", f"cannot start: {exc}")
        log.finish(args.run_id, "FAILED:start", reason=str(exc))
        return 1
    files.write_progress({"worker_pid": os.getpid(), "child_pid": child.pid})

    done = threading.Event()
    stopping = threading.Event()

    def beat() -> None:
        while not done.is_set():
            files.write_heartbeat(clock.now(), step="running")
            if files.marker("STOP") and not stopping.is_set():
                stopping.set()
                child.terminate()
            done.wait(args.heartbeat_s)

    thread = threading.Thread(target=beat, daemon=True)
    thread.start()
    code = child.wait()
    done.set()
    thread.join()

    if stopping.is_set():
        log.finish(args.run_id, "STOPPED", reason="stop requested")
    elif code == 0:
        files.write_marker("DONE")
        log.finish(args.run_id, "DONE")
    else:
        files.write_marker("FAILED", f"exit {code}")
        log.finish(args.run_id, f"FAILED:exit-{code}", reason=f"exit code {code}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
