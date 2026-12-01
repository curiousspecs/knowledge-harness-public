"""Retraction status (KH-06), read from the same index responses as the existence check."""

from __future__ import annotations

from dataclasses import dataclass, field

from knowledgeharness.citations.model import IndexRecord


@dataclass(frozen=True)
class RetractionStatus:
    checked: str  # yes, no, not-checkable
    flagged: bool
    sources: tuple[str, ...] = ()
    data_date: str | None = None
    cause: str | None = None
    notes: tuple[str, ...] = field(default=())

    def to_dict(self) -> dict[str, object]:
        return {
            "checked": self.checked,
            "sources": list(self.sources),
            "data_date": self.data_date,
            "flagged": self.flagged,
            "cause": self.cause,
        }


def retraction_status(
    records: list[IndexRecord], failures: list[str], has_doi: bool
) -> RetractionStatus:
    """`records` are the matched index records; `failures` the causes of failed lookups.

    Crossref was asked for its update fields, so a record without them reads as no update.
    OpenAlex without an `is_retracted` field is unknown, not clean."""
    sources: list[str] = []
    flagged = False
    dates: list[str] = []
    for rec in records:
        if rec.index == "crossref":
            sources.append("crossref")
            flagged = flagged or bool(rec.retraction and rec.retraction.flagged)
        elif rec.retraction is not None:
            sources.append("openalex")
            flagged = flagged or rec.retraction.flagged
        else:
            continue
        dates.append(rec.retrieved_at)
    if sources:
        cause = "; ".join(failures) if failures else None
        return RetractionStatus("yes", flagged, tuple(sources), max(dates), cause)
    if failures:
        return RetractionStatus("no", False, (), None, "; ".join(failures))
    return RetractionStatus(
        "not-checkable",
        False,
        (),
        None,
        "no DOI and no matched record" if not has_doi else "no index record to read",
    )
