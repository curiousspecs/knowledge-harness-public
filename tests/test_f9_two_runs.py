"""Fault F9: two runs at once on one store. The second is refused or waits; no interleaving."""

from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from helpers import report

from knowledgeharness.clock import FixedClock
from knowledgeharness.records import LockTimeoutError, RecordStore
from knowledgeharness.scoring import Rate
from knowledgeharness.store import open_run, verify

CHILD = textwrap.dedent(
    """
    import sys
    from datetime import UTC, datetime
    from pathlib import Path
    from knowledgeharness.clock import FixedClock
    from knowledgeharness.records import LockTimeoutError
    from knowledgeharness.store import open_run

    path, run_id, wait, n = Path(sys.argv[1]), sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
    clock = FixedClock(datetime(2026, 11, 15, tzinfo=UTC))
    try:
        w = open_run(path, clock=clock, wait=wait)
    except LockTimeoutError:
        print("REFUSED")
        sys.exit(3)
    for i in range(n):
        w.append({"i": i, "who": run_id})
    w.close()
    print("DONE")
    """
)


def _child(path: Path, run_id: str, wait: float, n: int) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, "-c", CHILD, str(path), run_id, str(wait), str(n)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_second_run_in_another_process_is_refused(store_path: Path, clock: FixedClock) -> None:
    writer = open_run(store_path, clock=clock)
    writer.append({"i": 0, "who": "run-A"})
    proc = _child(store_path, "run-B", 0.0, 3)
    out, err = proc.communicate(timeout=60)
    refused = proc.returncode == 3 and "REFUSED" in out
    writer.append({"i": 1, "who": "run-A"})
    writer.close()
    report("F9 second run refused", Rate(1 if refused else 0, 1))
    assert refused, (out, err)
    assert verify(store_path).ok
    assert [r.data["who"] for r in RecordStore(store_path).records()] == ["run-A", "run-A"]


def test_second_writer_in_the_same_process_is_refused(store_path: Path, clock: FixedClock) -> None:
    writer = open_run(store_path, clock=clock)
    with pytest.raises(LockTimeoutError):
        open_run(store_path, clock=clock)
    writer.close()
    second = open_run(store_path, clock=clock)
    second.close()


def test_waiting_runs_do_not_interleave(store_path: Path) -> None:
    store_path.parent.mkdir(parents=True, exist_ok=True)
    procs = [_child(store_path, f"run-{c}", 60.0, 25) for c in "ABC"]
    for p in procs:
        out, err = p.communicate(timeout=120)
        assert p.returncode == 0, (out, err)
    result = verify(store_path)
    assert result.ok, result.describe()
    owners = [r.data["who"] for r in RecordStore(store_path).records()]
    assert len(owners) == 75
    blocks = [owners[i] for i in range(len(owners)) if i == 0 or owners[i] != owners[i - 1]]
    assert sorted(blocks) == ["run-A", "run-B", "run-C"], blocks
