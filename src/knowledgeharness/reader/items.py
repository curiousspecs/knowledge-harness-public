"""Reader types: the window, the raw item an adapter returns, the normalised item and the
read receipt (docs/22 section 3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

READ_WITH_ITEMS = "READ-WITH-ITEMS"
READ_EMPTY = "READ-EMPTY"
PARTIAL = "PARTIAL"
NOT_READ = "NOT-READ"

# Items from these kinds carry text nobody at the harness wrote (docs/22 section 1).
UNTRUSTED_KINDS = frozenset({"mail", "event", "whatsapp", "page"})


@dataclass(frozen=True)
class Window:
    start: datetime
    end: datetime
    query: str = ""

    def as_record(self) -> dict[str, Any]:
        return {"start": self.start.isoformat(), "end": self.end.isoformat(), "query": self.query}


@dataclass(frozen=True)
class Canary:
    """A known-positive item the user created once. `window` is where it can be found;
    None means the window of the real read."""

    item_id: str
    window: Window | None = None


@dataclass(frozen=True)
class RawItem:
    source_id: str
    title: str
    body: str | None = None
    truncated: bool = False
    fields: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AdapterRead:
    items: list[RawItem]
    continuation: str | None = None
    expected_count: int | None = None
    metadata_only: bool = False
    pages: int = 1


class SourceAdapter(Protocol):
    source: str
    item_kind: str
    route: str
    adapter: str
    adapter_version: str

    def read(self, window: Window) -> AdapterRead:
        """Read the window through this source's own route. May raise: the reader turns an
        exception into NOT-READ with the error as its cause."""
        ...


@dataclass(frozen=True)
class ReaderItem:
    item_id: str
    item_kind: str
    source: str
    source_id: str
    read_at: str
    receipt_id: str
    adapter: str
    adapter_version: str
    route: str
    title: str
    untrusted: bool
    organ_scope: list[str]
    body_ref: str | None = None
    body_len: int = 0
    truncated: bool = False
    flags: list[str] = field(default_factory=list)
    start: str | None = None
    end: str | None = None
    all_day: bool | None = None
    tz: str | None = None
    attendee_count: int | None = None
    organiser_is_owner: bool | None = None
    due: str | None = None
    status: str | None = None
    src: str | None = None
    cal: str | None = None
    checked: bool | None = None
    evidence: str | None = None


@dataclass(frozen=True)
class Receipt:
    receipt_id: str
    source: str
    item_kind: str
    route: str
    window: dict[str, Any]
    outcome: str
    probe: dict[str, Any]
    completeness: dict[str, Any]
    cause: str
    item_count: int
    read_at: str

    @property
    def unread(self) -> bool:
        """Listed in the briefing's Not checked section."""
        return self.outcome in (PARTIAL, NOT_READ)


@dataclass(frozen=True)
class ReadResult:
    receipts: list[Receipt]
    items: list[ReaderItem]

    @property
    def unread(self) -> list[Receipt]:
        return [r for r in self.receipts if r.unread]
