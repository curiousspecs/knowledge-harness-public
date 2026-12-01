"""Search and screening logs (KH-17): append-only.

A log is a record store of its own: each row is a search (`query`, `index`, `date`, `count`,
`decision`). The record store's chain and head anchor make an edit to any earlier row visible:
`check_search_log` rereads the log and names the line where it stops being the log that was
written. Lines appended after the last anchor are allowed; nothing else is.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.clock import Clock
from knowledgeharness.runtime.stores import append_record, stamp
from knowledgeharness.store import verify


@dataclass(frozen=True)
class Finding:
    line: int
    kind: str  # the store's break kind: seal, chain, sequence, anchor, torn-tail, ...
    detail: str

    def describe(self) -> str:
        return f"search log changed at line {self.line}: {self.kind}: {self.detail}"


class SearchLog:
    def __init__(self, path: Path, clock: Clock) -> None:
        self.path = Path(path)
        self._clock = clock

    def append(self, *, query: str, index: str, count: int, decision: str) -> None:
        append_record(
            self.path,
            stamp(
                "RUN",
                {
                    "kind": "search",
                    "query": query,
                    "index": index,
                    "date": self._clock.now().date().isoformat(),
                    "count": count,
                    "decision": decision,
                },
            ),
            clock=self._clock,
        )


def _edit_findings(path: Path) -> list[Finding]:
    report = verify(path)
    if report.brk is None:
        return []
    return [Finding(report.brk.line, report.brk.kind, report.brk.detail)]


def check_search_log(path: Path) -> list[Finding]:
    """Findings for a log that is not the log that was written; empty if it is."""
    return _edit_findings(Path(path))
