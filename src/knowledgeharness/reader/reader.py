"""The Unified Reader (UR): `read(sources, window)` returns normalised items and one receipt
per source. A source that was not read is listed, never left out (KH-45, KH-26).

A source ends READ-WITH-ITEMS, READ-EMPTY, PARTIAL or NOT-READ (docs/21 section 3.4). The
known-positive probe asks for the source's canary through the same adapter and read method as
the real read; no canary seen means NOT-READ whatever else came back, and no canary
configured caps the outcome at PARTIAL. Reads only: no adapter exposes a write.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.reader.items import (
    NOT_READ,
    UNTRUSTED_KINDS,
    AdapterRead,
    Canary,
    ReaderItem,
    ReadResult,
    Receipt,
    SourceAdapter,
    Window,
)
from knowledgeharness.reader.outcome import decide
from knowledgeharness.store import RunWriter, open_run

COMPONENT = "UR"
_ITEM_FIELDS = (
    "start", "end", "all_day", "tz", "attendee_count", "organiser_is_owner",
    "due", "status", "src", "cal", "checked", "evidence",
)  # fmt: skip


def _error(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"


@dataclass
class UnifiedReader:
    data_root: Path
    clock: Clock
    run_id: str
    organ_scopes: Mapping[str, list[str]]
    _writer: RunWriter
    _item_ids: dict[tuple[str, str], str]
    _registry: dict[str, tuple[SourceAdapter, Canary | None]]

    @classmethod
    def open(
        cls,
        data_root: Path,
        *,
        clock: Clock,
        run_id: str,
        organ_scopes: Mapping[str, list[str]] | None = None,
    ) -> UnifiedReader:
        data_root = Path(data_root)
        writer = open_run(data_root / "reads.jsonl", clock=clock)
        ids: dict[tuple[str, str], str] = {}
        for rec in writer.store.records():
            d = rec.data
            if d.get("kind") == "reader_item":
                ids.setdefault((str(d["source"]), str(d["source_id"])), str(d["item_id"]))
        return cls(data_root, clock, run_id, dict(organ_scopes or {}), writer, ids, {})

    def close(self) -> None:
        self._writer.close()

    def __enter__(self) -> UnifiedReader:
        return self

    def __exit__(
        self, et: type[BaseException] | None, ev: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def register(self, adapter: SourceAdapter, *, canary: Canary | None) -> None:
        self._registry[adapter.source] = (adapter, canary)

    # -- reading -----------------------------------------------------------------------

    def read(self, window: Window, sources: Sequence[str] | None = None) -> ReadResult:
        names = list(sources) if sources is not None else list(self._registry)
        receipts: list[Receipt] = []
        items: list[ReaderItem] = []
        for name in names:
            receipt, got = self._read_source(name, window)
            receipts.append(receipt)
            items += got
        return ReadResult(receipts, items)

    def _read_source(self, name: str, window: Window) -> tuple[Receipt, list[ReaderItem]]:
        now = self.clock.now().isoformat()
        receipt_id = new_id("rcpt", self.clock)
        entry = self._registry.get(name)
        if entry is None:
            receipt = Receipt(
                receipt_id, name, "unknown", "none", window.as_record(), NOT_READ,
                {"canary_id": None, "asked_at": now, "seen": "not-asked"},
                {"pages": 0, "continuation_left": False, "expected": None, "received": 0,
                 "cap_hits": 0, "metadata_only": False},
                "no adapter registered for this source", 0, now,
            )  # fmt: skip
            self._write_receipt(receipt)
            return receipt, []
        adapter, canary = entry
        try:
            real: AdapterRead | None = adapter.read(window)
            failure = ""
        except Exception as exc:
            real, failure = None, _error(exc)
        probe, seen = self._probe(adapter, canary, window, asked=real is not None, at=now)
        if real is None:
            outcome, cause, real = NOT_READ, failure, AdapterRead([])
        else:
            cap_hits = sum(1 for i in real.items if i.truncated)
            outcome, cause = decide(real, canary, seen, cap_hits)
            if probe["seen"] is False and probe.get("error"):
                cause = f"{cause} ({probe['error']})"
        kept = [] if outcome == NOT_READ else real.items
        cap_hits = sum(1 for i in kept if i.truncated)
        receipt = Receipt(
            receipt_id, name, adapter.item_kind, adapter.route, window.as_record(), outcome,
            {k: v for k, v in probe.items() if k != "error"},
            {"pages": real.pages, "continuation_left": bool(real.continuation),
             "expected": real.expected_count, "received": len(real.items), "cap_hits": cap_hits,
             "metadata_only": real.metadata_only},
            cause, len(kept), now,
        )  # fmt: skip
        self._write_receipt(receipt)
        flags = ["partial"] if outcome == "PARTIAL" else []
        out = [self._item(adapter, receipt, raw, flags, now) for raw in kept]
        return receipt, out

    def _probe(
        self, adapter: SourceAdapter, canary: Canary | None, window: Window, *, asked: bool, at: str
    ) -> tuple[dict[str, Any], bool | str]:
        if canary is None:
            return {"canary_id": None, "asked_at": at, "seen": "none-configured"}, "none-configured"
        if not asked:
            return {"canary_id": canary.item_id, "asked_at": at, "seen": "not-asked"}, False
        try:
            found = adapter.read(canary.window or window)
            seen = any(i.source_id == canary.item_id for i in found.items)
            probe: dict[str, Any] = {"canary_id": canary.item_id, "asked_at": at, "seen": seen}
        except Exception as exc:
            seen = False
            probe = {
                "canary_id": canary.item_id,
                "asked_at": at,
                "seen": False,
                "error": _error(exc),
            }
        return probe, seen

    # -- records -----------------------------------------------------------------------

    def _provenance(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "component": COMPONENT, "harness_version": __version__}

    def _write_receipt(self, r: Receipt) -> None:
        self._writer.append(
            {
                "kind": "read_receipt",
                "receipt_id": r.receipt_id,
                "source": r.source,
                "item_kind": r.item_kind,
                "route": r.route,
                "window": r.window,
                "outcome": r.outcome,
                "probe": r.probe,
                "completeness": r.completeness,
                "cause": r.cause,
                "item_count": r.item_count,
                "read_at": r.read_at,
                **self._provenance(),
            }
        )

    def _blob(self, text: str) -> str:
        data = text.encode("utf-8")
        digest = hashlib.sha256(data).hexdigest()
        path = self.data_root / "blobs" / digest
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_bytes(data)
            os.replace(tmp, path)
        return digest

    def _item(
        self, adapter: SourceAdapter, receipt: Receipt, raw: Any, flags: list[str], now: str
    ) -> ReaderItem:
        key = (adapter.source, raw.source_id)
        item_id = self._item_ids.get(key)
        if item_id is None:
            item_id = self._item_ids[key] = new_id("item", self.clock)
        body = raw.body
        item = ReaderItem(
            item_id=item_id,
            item_kind=adapter.item_kind,
            source=adapter.source,
            source_id=raw.source_id,
            read_at=now,
            receipt_id=receipt.receipt_id,
            adapter=adapter.adapter,
            adapter_version=adapter.adapter_version,
            route=adapter.route,
            title=raw.title,
            untrusted=adapter.item_kind in UNTRUSTED_KINDS,
            organ_scope=list(self.organ_scopes.get(adapter.source, ["unassigned"])),
            body_ref=self._blob(body) if body else None,
            body_len=len(body) if body else 0,
            truncated=raw.truncated,
            flags=list(flags),
            **{k: raw.fields.get(k) for k in _ITEM_FIELDS},
        )
        self._writer.append(
            {
                "kind": "reader_item",
                **{k: getattr(item, k) for k in item.__dataclass_fields__},
                **self._provenance(),
            }
        )
        return item
