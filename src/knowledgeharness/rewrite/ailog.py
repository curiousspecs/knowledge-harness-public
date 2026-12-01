"""The AI-use log (KH-12, data model section 8): one append-only record at the moment a model
or skill touches a span. A rewrite that cannot write its record does not run.

`pieces/<piece_id>/ai_use.jsonl`. A record is never edited; a later record with `supersedes`
replaces it as the current state. The log holds no detector score.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.records import JsonValue
from knowledgeharness.runtime.stores import append_record, read_data, stamp
from knowledgeharness.store import verify

COMPONENT = "RG"


class LogUnwritable(RuntimeError):
    """The record could not be written."""


class LogDamaged(RuntimeError):
    """The log fails verification (a break, a truncation, a missing file)."""


class AiUseLog:
    def __init__(self, data_root: Path, piece_id: str, clock: Clock, run_id: str) -> None:
        self.path = Path(data_root) / "pieces" / piece_id / "ai_use.jsonl"
        self.piece_id = piece_id
        self.clock = clock
        self.run_id = run_id

    def check(self) -> None:
        """Verify the chain and its head anchor; a missing log with an anchor is damage."""
        report = verify(self.path)
        if not report.ok:
            raise LogDamaged(f"{self.path.name}: {report.describe()}")

    def records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        self.check()
        return read_data(self.path, "ai_use")

    def current(self) -> list[dict[str, Any]]:
        recs = self.records()
        gone = {r["supersedes"] for r in recs if r.get("supersedes")}
        return [r for r in recs if r["aiu_id"] not in gone]

    def append(self, fields: Mapping[str, Any], *, supersedes: str | None = None) -> str:
        aiu_id = new_id("aiu", self.clock)
        data: dict[str, JsonValue] = {
            **fields,
            "kind": "ai_use",
            "aiu_id": aiu_id,
            "piece_id": self.piece_id,
            "at": self.clock.now().isoformat(),
            "run_id": self.run_id,
        }
        if supersedes:
            data["supersedes"] = supersedes
        try:
            if self.path.exists():
                self.check()
            append_record(self.path, stamp(COMPONENT, data), clock=self.clock)
        except Exception as exc:
            raise LogUnwritable(f"{self.path}: {exc}") from exc
        return aiu_id
