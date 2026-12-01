# Vendored from curiousspecs/lab-harness, file src/labharness/records/locking.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""A cross-process exclusive lock held on a side file.

The lock is an OS-level byte-range lock (``msvcrt.locking`` on Windows,
``fcntl.flock`` elsewhere) on a dedicated ``<store>.lock`` file. The operating
system releases it when the holding process dies, so a killed writer cannot
leave a stale lock behind. The lock file itself is never deleted: removing it
while another process waits on it would let two holders in.

Every acquisition opens its own descriptor, so the lock also excludes threads
of one process from each other.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from types import TracebackType

from knowledgeharness.records.errors import LockTimeoutError

if sys.platform == "win32":
    import msvcrt

    def _try_lock(fd: int) -> bool:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


class FileLock:
    """Exclusive lock on ``path``; use as a context manager. Not re-entrant."""

    def __init__(self, path: Path, *, timeout: float = 30.0, poll_interval: float = 0.01) -> None:
        self._path = path
        self._timeout = timeout
        self._poll_interval = poll_interval
        self._fd: int | None = None

    @property
    def held(self) -> bool:
        return self._fd is not None

    def acquire(self) -> None:
        if self._fd is not None:
            raise RuntimeError("lock already held by this object")
        fd = os.open(self._path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + self._timeout
        try:
            while not _try_lock(fd):
                if time.monotonic() >= deadline:
                    raise LockTimeoutError(
                        f"could not lock {self._path} within {self._timeout:g} s"
                    )
                time.sleep(self._poll_interval)
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd

    def release(self) -> None:
        fd = self._fd
        if fd is None:
            return
        self._fd = None
        try:
            _unlock(fd)
        finally:
            os.close(fd)

    def __enter__(self) -> FileLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
