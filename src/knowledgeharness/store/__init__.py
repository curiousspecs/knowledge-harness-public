"""The harness's layer over the vendored record store (`knowledgeharness.records`).

`knowledgeharness.records` is lab-harness `labharness.records` copied at one commit and
never edited here (see `vendoring` and `records/VENDORED.json`). This package adds what
the harness needs on top, through the vendored API only: the head anchor, one run per
store, the wider synced-folder list, the format's test vectors and the drift check.
Format: docs/spec/records.md.
"""

from knowledgeharness.store.anchor import (
    Anchor,
    AnchoredReport,
    anchor_path,
    read_anchor,
    verify,
    write_anchor,
)
from knowledgeharness.store.pathguard import (
    KH_SYNC_DENY_FRAGMENTS,
    check_store_path,
    synced_reason,
)
from knowledgeharness.store.writer import RunWriter, StoreWriteFailed, open_run, run_lock_path

__all__ = [
    "KH_SYNC_DENY_FRAGMENTS",
    "Anchor",
    "AnchoredReport",
    "RunWriter",
    "StoreWriteFailed",
    "anchor_path",
    "check_store_path",
    "open_run",
    "read_anchor",
    "run_lock_path",
    "synced_reason",
    "verify",
    "write_anchor",
]
