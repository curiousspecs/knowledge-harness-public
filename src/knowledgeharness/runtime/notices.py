"""Notices (KH-35 as amended): a notice is always a file in the outbound sink, and goes to the
installation's notice channel as well if the profile names one.

The file sink is the harness's outbox (`<data root>/outbox/notices/`): written once, never
overwritten. The channel is an adapter of an optional module (for example chat notifications),
reached by the name the profile gives; a profile that names a channel whose module is off is
refused at start. A channel that fails never costs the file.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from knowledgeharness.runtime.profile import InstallationProfile


class ChannelNotLoaded(RuntimeError):
    """The profile names a notice channel that no enabled module provides."""


@dataclass(frozen=True)
class Notice:
    source: str
    kind: str  # e.g. "stand-down"
    day: date  # the local calendar day the notice is issued
    body: str


@dataclass(frozen=True)
class FileReceipt:
    path: Path
    already_written: bool


class FileSink:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def write(self, notice: Notice) -> FileReceipt:
        self.root.mkdir(parents=True, exist_ok=True)
        slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in notice.source)
        path = self.root / f"{notice.day.isoformat()}-{notice.kind}-{slug}.txt"
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0))
        except FileExistsError:
            return FileReceipt(path, True)
        with os.fdopen(fd, "wb") as fh:
            fh.write(notice.body.encode("utf-8"))
            fh.flush()
            os.fsync(fh.fileno())
        return FileReceipt(path, False)


@dataclass(frozen=True)
class NoticeReceipt:
    file: Path
    already_written: bool
    channel: str | None
    channel_error: str | None


class Notifier:
    def __init__(self, profile: InstallationProfile, adapters: Mapping[str, Any]) -> None:
        self._profile = profile
        self.sink = FileSink(profile.path("outbox", "notices"))
        self._channel: Callable[[str], object] | None = None
        name = profile.notice_channel
        if name is not None:
            if name not in adapters:
                raise ChannelNotLoaded(
                    f"notice channel {name!r} is not provided by any enabled module"
                )
            self._channel = adapters[name]

    def send(self, notice: Notice) -> NoticeReceipt:
        """The file first, always; then the channel if there is one."""
        receipt = self.sink.write(notice)
        error: str | None = None
        if self._channel is not None and not receipt.already_written:
            try:
                self._channel(notice.body)
            except Exception as exc:
                error = str(exc)
        return NoticeReceipt(
            receipt.path, receipt.already_written, self._profile.notice_channel, error
        )
