"""Record Zotero Web API read responses for the Zotero adapter's tests, once.

Reads two public Zotero group libraries through `api.zotero.org` with no API key: the
collection 'Libraries and DH' of group 30 (eleven top-level items), and group 20 (one item
with a child note). The requests are the ones `ZoteroSource` makes for the calls below, sent
through `RecordingZoteroTransport`, one at a time and spaced by the adapter's own politeness
rules. Member names and publishers' abstracts are removed from the stored bodies (the adapter
reads neither). No key, contact address or name is sent.

Needs network access to api.zotero.org (`uv run python fixtures/_build/record_zotero.py`).
Existing recordings are reused, never overwritten; delete a file to record it again.
"""

from __future__ import annotations

import sys
from pathlib import Path

from knowledgeharness.clock import SystemClock
from knowledgeharness.refsource.zotero import ZoteroError, ZoteroSource
from knowledgeharness.refsource.zotero_http import LiveZoteroTransport, RecordingZoteroTransport

ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "zotero-01" / "input" / "recordings"
COLLECTION = "EFDH23BX"


def main() -> int:
    transport = RecordingZoteroTransport(LiveZoteroTransport(), RECORDINGS, clock=SystemClock())
    try:
        dh = ZoteroSource("groups/30", transport, collection=COLLECTION)
        print(f"groups/30 {COLLECTION}: {len(dh.list_items())} items")
        print("direct get C64IGQ9T:", dh.get("C64IGQ9T") is not None)
        print("direct get ZZZZZZZZ (a 404):", dh.get("ZZZZZZZZ") is None)
        print("locate estes_am_2005:", dh.locate("estes_am_2005"))
        small = ZoteroSource("groups/20", transport)
        print(f"groups/20: {len(small.list_items())} items")
        print("locate GSITPM7R:", small.locate("GSITPM7R"))
    except ZoteroError as exc:
        print(f"not recorded: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
