# Vendored from curiousspecs/lab-harness, file src/labharness/records/pathguard.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""Refuse store paths inside folders that a file-sync client manages.

A sync client may lock, rewrite, duplicate or delay a file it manages, which
breaks byte-exact appends. Detection is by path fragment, matched without
regard to case against both the absolute path as given and the path with
links and junctions resolved.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterable
from pathlib import Path

from knowledgeharness.records.errors import SyncedPathError

DEFAULT_SYNC_DENY_FRAGMENTS: tuple[str, ...] = (
    "My Drive",
    "OneDrive",
    "Google Drive",
    "Dropbox",
)


def find_sync_fragment(
    path: Path, deny_fragments: Iterable[str] = DEFAULT_SYNC_DENY_FRAGMENTS
) -> str | None:
    """Return the first deny-list fragment found in ``path``, or ``None``."""
    candidates = {str(path.absolute()).casefold()}
    with contextlib.suppress(OSError):  # resolve() of an unreadable link
        candidates.add(str(path.resolve()).casefold())
    for fragment in deny_fragments:
        needle = fragment.casefold()
        if needle and any(needle in candidate for candidate in candidates):
            return fragment
    return None


def check_store_path(
    path: Path,
    *,
    deny_fragments: Iterable[str] = DEFAULT_SYNC_DENY_FRAGMENTS,
    allow_synced_path: bool = False,
) -> None:
    """Raise :class:`SyncedPathError` if ``path`` is in a synced folder."""
    if allow_synced_path:
        return
    fragment = find_sync_fragment(path, deny_fragments)
    if fragment is not None:
        raise SyncedPathError(
            f"refusing record store at {path}: the path contains {fragment!r}, "
            "which marks a synced folder; keep records outside sync clients"
        )
