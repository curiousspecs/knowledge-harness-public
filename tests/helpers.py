"""Helpers shared by tests."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.profile import InstallationProfile, Numbers
from knowledgeharness.scoring import Rate
from knowledgeharness.store import open_run
from knowledgeharness.store.conformance import rechain, reencode

__all__ = ["rechain", "reencode", "report", "write_store"]


def write_store(path: Path, clock: FixedClock, n: int, *, anchor: bool = True) -> list[bytes]:
    """Write n records through the harness writer and return the lines (each with its LF)."""
    writer = open_run(path, clock=clock)
    for i in range(n):
        writer.append({"i": i, "text": f"record {i}"})
        clock.advance_seconds(1)
    if anchor:
        writer.close()
    else:
        writer.release_without_anchor()
    return path.read_bytes().splitlines(keepends=True)


def report(label: str, rate: Rate) -> None:
    print(f"{label}: {rate}")


# -- runtime (increment 5) ---------------------------------------------------------------


def make_profile(tmp_path: Path, **kw: Any) -> InstallationProfile:
    """A profile whose data root is under tmp_path. Fast heartbeat numbers, zone UTC."""
    kw.setdefault("numbers", Numbers(heartbeat_s=0.2, stale_s=1.0))
    kw.setdefault("timezone", "UTC")
    return InstallationProfile(data_root=tmp_path / "data", **kw)


def wait_for(predicate: Callable[[], bool], timeout: float = 30.0, what: str = "condition") -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError(f"timed out waiting for {what}")


def wait_exit(proc: subprocess.Popen[Any], timeout: float = 30.0) -> int:
    return proc.wait(timeout=timeout)
