"""Field-by-field reason codes (KH-02). No model at any point.

Rules: docs/re/claim-integrity/FINDINGS.md section 4, steps 5 to 8.
"""

from __future__ import annotations

import re

from knowledgeharness.citations.model import IndexRecord, Reason
from knowledgeharness.refsource import Person
from knowledgeharness.textnorm import (
    THRESHOLDS,
    main_title,
    normalise_title,
    same_surname,
    title_or_main_similarity,
    title_similarity,
)

__all__ = [
    "THRESHOLDS",
    "Reason",
    "author_reasons",
    "doi_points_elsewhere",
    "index_disagreements",
    "title_reasons",
    "venue_reasons",
    "year_reasons",
]


def year_reasons(cited_year: str | None, rec: IndexRecord) -> list[Reason]:
    if cited_year is None or rec.year is None:
        return []
    m = re.fullmatch(r"\s*(\d{4})\s*", cited_year)
    detail = {"cited": cited_year, "found": str(rec.year), "index": rec.index}
    if m is None:
        return [
            Reason(
                "YEAR DIFFERS",
                "flag",
                rec.index,
                detail,
                f"cited year {cited_year!r} is not a year",
            )
        ]
    cited = int(m.group(1))
    if cited == rec.year:
        return []
    if abs(cited - rec.year) == 1 and cited in rec.years and len(set(rec.years)) > 1:
        return [
            Reason(
                "YEAR VARIANT",
                "info",
                rec.index,
                detail,
                f"{rec.index} holds both {cited} and {rec.year}",
            )
        ]
    return [
        Reason(
            "YEAR DIFFERS",
            "flag",
            rec.index,
            detail,
            f"cited {cited_year}, {rec.index} has {rec.year}",
        )
    ]


def author_reasons(cited: tuple[Person, ...], et_al: bool, rec: IndexRecord) -> list[Reason]:
    if not cited or not rec.authors:
        return []
    found = [p.family for p in rec.authors]
    given = [p.family for p in cited]
    taken: set[int] = set()
    positions: list[int] = []
    extra: list[str] = []
    for name in given:
        hit = next(
            (j for j, f in enumerate(found) if j not in taken and same_surname(name, f)), None
        )
        if hit is None:
            extra.append(name)
        else:
            taken.add(hit)
            positions.append(hit)
    missing = [] if et_al else [f for j, f in enumerate(found) if j not in taken]
    reordered = positions != sorted(positions)
    if not (extra or missing or reordered):
        return []
    detail = {
        "missing": missing,
        "extra": extra,
        "reordered": reordered,
        "cited": given,
        "found": found,
        "index": rec.index,
    }
    return [Reason("AUTHOR DIFFERS", "flag", rec.index, detail, f"authors differ from {rec.index}")]


def title_reasons(cited_title: str | None, rec: IndexRecord) -> list[Reason]:
    if not cited_title or not rec.title:
        return []
    a, b = normalise_title(cited_title), normalise_title(rec.title)
    if a == b:
        return []
    detail: dict[str, object] = {"cited": cited_title, "found": rec.title, "index": rec.index}
    if normalise_title(main_title(cited_title)) == b:
        detail["subtitle"] = "omitted"
        return [
            Reason(
                "TITLE DIFFERS", "info", rec.index, detail, "subtitle omitted from the index title"
            )
        ]
    if normalise_title(main_title(rec.title)) == a:
        detail["subtitle"] = "added"
        return [Reason("TITLE DIFFERS", "info", rec.index, detail, "subtitle added by the index")]
    return [Reason("TITLE DIFFERS", "flag", rec.index, detail, f"title differs from {rec.index}")]


def _venue_key(s: str) -> str:
    return normalise_title(re.sub(r"^\s*the\s+", "", s, flags=re.IGNORECASE))


def venue_reasons(item_type: str, cited_container: str | None, rec: IndexRecord) -> list[Reason]:
    if item_type not in ("article", "chapter") or not cited_container or not rec.container:
        return []
    if _venue_key(cited_container) == _venue_key(rec.container):
        return []
    if (
        title_similarity(_venue_key(cited_container), _venue_key(rec.container))
        >= THRESHOLDS.accept
    ):
        return []
    detail = {"cited": cited_container, "found": rec.container, "index": rec.index}
    return [Reason("VENUE DIFFERS", "flag", rec.index, detail, f"venue differs from {rec.index}")]


def doi_points_elsewhere(cited_title: str | None, rec: IndexRecord) -> bool:
    """The cited DOI resolves to a record whose title does not match the cited title."""
    if not cited_title or not rec.title:
        return False
    return title_or_main_similarity(cited_title, rec.title) < THRESHOLDS.possible


def _variant(a: IndexRecord, b: IndexRecord) -> bool:
    return (
        a.year is not None
        and b.year is not None
        and (b.year in a.years or a.year in b.years)
        and abs(a.year - b.year) <= 1
    )


def index_disagreements(records: list[IndexRecord]) -> list[Reason]:
    """Two indexes that differ with each other, reported with both values, never resolved."""
    out: list[Reason] = []
    by_index: dict[str, IndexRecord] = {}
    for r in records:
        by_index.setdefault(r.index, r)
    if len(by_index) < 2:
        return out
    a, b = list(by_index.values())[:2]
    if a.year is not None and b.year is not None and a.year != b.year and not _variant(a, b):
        out.append(
            Reason(
                "INDEXES DISAGREE", "flag", None,
                {"field": "year", "values": {a.index: a.year, b.index: b.year}},
                f"{a.index} says {a.year}, {b.index} says {b.year}",
            )
        )  # fmt: skip
    if a.authors and b.authors:
        fa, fb = [p.family for p in a.authors], [p.family for p in b.authors]
        if len(fa) != len(fb) or not all(same_surname(x, y) for x, y in zip(fa, fb, strict=True)):
            out.append(
                Reason(
                    "INDEXES DISAGREE", "flag", None,
                    {"field": "authors", "values": {a.index: fa, b.index: fb}},
                    "the indexes list different authors",
                )
            )  # fmt: skip
    if a.title and b.title and title_or_main_similarity(a.title, b.title) < 1.0:
        out.append(
            Reason(
                "INDEXES DISAGREE", "info", None,
                {"field": "title", "values": {a.index: a.title, b.index: b.title}},
                "the indexes word the title differently",
            )
        )  # fmt: skip
    if a.container and b.container and _venue_key(a.container) != _venue_key(b.container):
        out.append(
            Reason(
                "INDEXES DISAGREE", "info", None,
                {"field": "venue", "values": {a.index: a.container, b.index: b.container}},
                "the indexes name the venue differently",
            )
        )  # fmt: skip
    return out
