# Vendored from curiousspecs/lab-harness, file src/labharness/records/errors.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""Exceptions raised by the record store."""

from __future__ import annotations

from dataclasses import dataclass


class RecordStoreError(Exception):
    """Base class for every record-store failure."""


class SyncedPathError(RecordStoreError):
    """The store path lies inside a folder that a sync client manages."""


class LockTimeoutError(RecordStoreError):
    """The store lock could not be taken within the timeout."""


class RecordDataError(RecordStoreError):
    """The payload cannot be written as one canonical JSON line."""


class ReadBackError(RecordStoreError):
    """The bytes on disk after an append differ from the bytes that were written."""


class TornTailError(RecordStoreError):
    """The file ends in a partial line; ``recover()`` must run before any append."""


@dataclass(frozen=True)
class Break:
    """The first point at which a store file stops being a valid chain.

    ``line`` is 1-based. ``kind`` is one of the ``KIND_*`` constants in
    :mod:`knowledgeharness.records.store`.
    """

    line: int
    kind: str
    detail: str

    def __str__(self) -> str:
        return f"line {self.line}: {self.kind}: {self.detail}"


class ChainBreakError(RecordStoreError):
    """The store file is not a valid chain; carries the first :class:`Break`."""

    def __init__(self, brk: Break) -> None:
        super().__init__(str(brk))
        self.brk = brk
