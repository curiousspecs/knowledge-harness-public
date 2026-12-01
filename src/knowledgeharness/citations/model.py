"""Shapes the citation check passes around (data model section 6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from knowledgeharness.refsource import Person

Severity = Literal["flag", "info"]


@dataclass(frozen=True)
class Reason:
    code: str
    severity: Severity
    index: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "severity": self.severity,
            "index": self.index,
            "detail": self.detail,
            "text": self.text or self.code,
        }


@dataclass(frozen=True)
class Retraction:
    flagged: bool
    sources: tuple[str, ...]


@dataclass(frozen=True)
class IndexRecord:
    """One work as an index returned it. Values are the index's, not normalised."""

    index: str
    title: str | None = None
    authors: tuple[Person, ...] = ()
    year: int | None = None
    years: tuple[int, ...] = ()
    container: str | None = None
    doi: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    item_type: str | None = None
    retraction: Retraction | None = None
    is_notice: bool = False
    response_ref: str = ""
    retrieved_at: str = ""
    via: str = "doi"


@dataclass(frozen=True)
class Candidate:
    title: str
    year: int | None
    doi: str | None
    score: float
