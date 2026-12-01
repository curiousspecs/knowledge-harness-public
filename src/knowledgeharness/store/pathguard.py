"""The harness's synced-folder refusal: the vendored guard with more names and roots (KH-40).

lab-harness refuses paths containing "My Drive", "OneDrive", "Google Drive" or
"Dropbox". The harness adds the other names its owner's machines use, and any folder
listed in KH_SYNCED_ROOTS (separated by the platform's path separator). Matching is the
vendored guard's: a case-insensitive substring of the absolute and the resolved path.
"""

from __future__ import annotations

import os
from pathlib import Path

from knowledgeharness.records import pathguard as _vendored
from knowledgeharness.records.errors import SyncedPathError

KH_SYNC_DENY_FRAGMENTS: tuple[str, ...] = (
    *_vendored.DEFAULT_SYNC_DENY_FRAGMENTS,
    "GoogleDrive",
    "Shared drives",
    "iCloud Drive",
    "iCloudDrive",
    "Mobile Documents",
    "com~apple~CloudDocs",
    "CloudStorage",
)


def _extra_roots() -> list[Path]:
    raw = os.environ.get("KH_SYNCED_ROOTS", "")
    return [Path(p).absolute() for p in raw.split(os.pathsep) if p.strip()]


def _root_reason(path: Path) -> str | None:
    absolute = path.absolute()
    for root in _extra_roots():
        if absolute == root or root in absolute.parents:
            return f"inside KH_SYNCED_ROOTS entry {root}"
    return None


def synced_reason(path: Path) -> str | None:
    """Why `path` counts as synced, or None."""
    fragment = _vendored.find_sync_fragment(Path(path), KH_SYNC_DENY_FRAGMENTS)
    if fragment is not None:
        return f"the path contains {fragment!r}, which marks a synced folder"
    return _root_reason(Path(path))


def check_store_path(path: Path) -> None:
    """Raise the vendored SyncedPathError if `path` is in a synced folder."""
    reason = synced_reason(path)
    if reason is not None:
        raise SyncedPathError(f"refusing record store at {path}: {reason}")
