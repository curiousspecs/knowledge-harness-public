# Vendored from curiousspecs/lab-harness, file src/labharness/records/__init__.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""Record Store: an append-only, hash-chained JSONL file that is the source of truth.

See :mod:`knowledgeharness.records.store` for the file format and guarantees, and
``docs/adr/0001-record-store.md`` for why it is built this way.
"""

from knowledgeharness.records.errors import (
    Break,
    ChainBreakError,
    LockTimeoutError,
    ReadBackError,
    RecordDataError,
    RecordStoreError,
    SyncedPathError,
    TornTailError,
)
from knowledgeharness.records.locking import FileLock
from knowledgeharness.records.pathguard import (
    DEFAULT_SYNC_DENY_FRAGMENTS,
    check_store_path,
    find_sync_fragment,
)
from knowledgeharness.records.store import (
    GENESIS_HASH,
    JsonValue,
    Record,
    RecordStore,
    RecoveryResult,
    VerifyReport,
    verify_file,
)

__all__ = [
    "DEFAULT_SYNC_DENY_FRAGMENTS",
    "GENESIS_HASH",
    "Break",
    "ChainBreakError",
    "FileLock",
    "JsonValue",
    "LockTimeoutError",
    "ReadBackError",
    "Record",
    "RecordDataError",
    "RecordStore",
    "RecordStoreError",
    "RecoveryResult",
    "SyncedPathError",
    "TornTailError",
    "VerifyReport",
    "check_store_path",
    "find_sync_fragment",
    "verify_file",
]
