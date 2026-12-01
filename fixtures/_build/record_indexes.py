"""Record Crossref and OpenAlex responses for the citation-check fixtures, once.

Runs the citation check live on the bibliographies of note-01, note-02 and
index-01/input/retraction.bib, through `RecordingTransport`, so the recordings hold exactly
the requests the check makes. One request at a time per index, spaced and backed off by the
check's own politeness rules. No contact address, `mailto`, name or key is sent.

Needs network access to api.crossref.org and api.openalex.org and the installed package
(`uv run python fixtures/_build/record_indexes.py`). Existing recordings are reused, never
overwritten; delete a file to record it again.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

from knowledgeharness.citations import run_check
from knowledgeharness.citations.indexes import LiveTransport, RecordingTransport
from knowledgeharness.clock import SystemClock
from knowledgeharness.refsource import FileSource

ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "index-01" / "input" / "recordings"
BIBLIOGRAPHIES = [
    ROOT / "note-01" / "input" / "refs.bib",
    ROOT / "note-02" / "input" / "refs.bib",
    ROOT / "index-01" / "input" / "retraction.bib",
]


def main() -> int:
    clock = SystemClock()
    transport = RecordingTransport(LiveTransport(), RECORDINGS, clock=clock)
    status = 0
    for bib in BIBLIOGRAPHIES:
        run = run_check(FileSource(bib), transport=transport, clock=clock, sleep=time.sleep)
        print(f"{bib.parent.parent.name}: {len(run.records())} citations")
        for rec in run.records():
            failed = [lk for lk in rec["lookups"] if lk["answered"] == "failed"]
            print(f"  {rec['citation_key']}: {rec['existence']}")
            for lk in failed:
                print(f"    not recorded: {lk['cause']}")
                status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())
