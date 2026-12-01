"""One run's writer: the harness's rules around the vendored `RecordStore`.

The vendored store locks `<store>.lock` for each append, so writers from several
processes interleave record by record and never tear a line. The harness adds:

- one run at a time per store (fault F9): `<store>.run.lock`, held from open to close
  with the vendored `FileLock`; a second run is refused, or waits `wait` seconds;
- the harness's wider synced-folder list (`knowledgeharness.store.pathguard`);
- verification of the whole store and its anchor before the first append; a store with
  any break is refused and left as it is;
- a writer that stops at the first failed write or read-back (fault F7);
- the head anchor, written when the run closes.

A lab-harness tool, which does not take the run lock, can still append between this
run's records; the chain and the anchor stay valid when it does.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import TracebackType

from knowledgeharness.clock import Clock
from knowledgeharness.records import (
    GENESIS_HASH,
    ChainBreakError,
    FileLock,
    JsonValue,
    Record,
    RecordDataError,
    RecordStore,
    RecordStoreError,
    verify_file,
)
from knowledgeharness.store.anchor import Anchor, anchor_path, verify, write_anchor
from knowledgeharness.store.pathguard import KH_SYNC_DENY_FRAGMENTS, check_store_path


class StoreWriteFailed(RecordStoreError):
    """An append was not written, or the writer stopped after an earlier failure."""


def run_lock_path(path: Path) -> Path:
    path = Path(path)
    return path.with_name(path.name + ".run.lock")


class RunWriter:
    """The one writer of a store for one run. Use `open_run`."""

    def __init__(self, path: Path, *, clock: Clock, wait: float = 0.0, fsync: bool = True) -> None:
        self.path = Path(path)
        check_store_path(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._store = RecordStore(
            self.path, deny_fragments=KH_SYNC_DENY_FRAGMENTS, fsync=fsync, clock=clock.now
        )
        self._run_lock = FileLock(run_lock_path(self.path), timeout=wait)
        self._run_lock.acquire()
        try:
            report = verify(self.path)
            if report.brk is not None:
                raise ChainBreakError(report.brk)
        except BaseException:
            self._run_lock.release()
            raise
        self._open = True
        self._failed: str | None = None

    @property
    def store(self) -> RecordStore:
        return self._store

    def append(self, data: Mapping[str, JsonValue]) -> Record:
        """Append one record. A refused payload writes nothing and the run goes on;
        any other failure stops the writer."""
        if not self._open:
            raise RuntimeError(f"{self.path}: writer is closed")
        if self._failed is not None:
            raise StoreWriteFailed(f"{self.path}: writer stopped after: {self._failed}")
        try:
            return self._store.append(data)
        except RecordDataError:
            raise
        except OSError as exc:
            self._failed = f"write failed: {exc}"
            raise StoreWriteFailed(f"{self.path}: append not written: {exc}") from exc
        except RecordStoreError as exc:  # read-back, torn tail, chain break
            self._failed = str(exc)
            raise

    def close(self) -> None:
        """End the run: write the head anchor if every append succeeded, release the lock."""
        if not self._open:
            return
        try:
            if self._failed is None:
                self._write_anchor()
        finally:
            self._open = False
            self._run_lock.release()

    def _write_anchor(self) -> None:
        with FileLock(self._store.lock_path):
            size = self.path.stat().st_size if self.path.exists() else 0
            report = verify_file(self.path, limit=size) if size else None
        if report is not None and report.brk is not None:
            raise ChainBreakError(report.brk)
        count = report.records if report is not None else 0
        head = report.head if report is not None else GENESIS_HASH
        write_anchor(anchor_path(self.path), Anchor(count, head, size))

    def release_without_anchor(self) -> None:
        """Release the lock and leave the anchor as it was (a run that did not end normally)."""
        if self._open:
            self._open = False
            self._run_lock.release()

    def __enter__(self) -> RunWriter:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()


def open_run(path: Path, *, clock: Clock, wait: float = 0.0, fsync: bool = True) -> RunWriter:
    """Open a store for one run: path guard, run lock, full verification with the anchor."""
    return RunWriter(path, clock=clock, wait=wait, fsync=fsync)
