"""A resumable step for the runtime tests. Not a test.

Writes records {"i": 0..4} to a store, one by one, continuing from the records already there.
`--pause-at N` stops after N records exist: with `--torn` after a half-written line,
touches the signal file and sleeps so the test can kill it there.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from knowledgeharness.clock import SystemClock
from knowledgeharness.records import RecordStore
from knowledgeharness.store import open_run

TOTAL = 5


def main(argv: list[str]) -> int:
    store, signal = Path(argv[0]), Path(argv[1])
    pause_at = int(argv[argv.index("--pause-at") + 1]) if "--pause-at" in argv else None
    torn = "--torn" in argv
    writer = open_run(store, clock=SystemClock())
    have = sum(1 for r in RecordStore(store).records() if r.kind == "record")
    for i in range(have, TOTAL):
        if pause_at is not None and i == pause_at:
            break
        writer.append({"i": i})
    else:
        writer.close()
        return 0
    if torn:
        with store.open("ab") as fh:
            fh.write(b'{"seq":')
    signal.write_text("paused", encoding="utf-8")
    time.sleep(120)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
