# ruff: noqa: E501
"""CL stage 1: claims from a draft (KH-01, KH-49; D24).

A claim is a sentence that states a fact about the world or about a source, or carries a
citation or a quotation. The author's own argument is listed and not checked. An author's `[n]`
marker declares a claim. Without a marker, a sentence is a claim when it carries a citation or a
quotation, or states a figure or a year, or reports what a named source or study says.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from knowledgeharness.claims.cites import Cite, note_cites, sentence_cites
from knowledgeharness.claims.draft import Draft, Sent, parse_draft
from knowledgeharness.claims.locator import Locator
from knowledgeharness.claims.textutil import lexicons, tokens
from knowledgeharness.refsource import Reference
from knowledgeharness.rewrite.spans import find_spans
from knowledgeharness.textnorm import fold, surname_tokens

EXTRACTOR = "rules-v1"
MIN_QUOTE_WORDS = 3
_STUDY_WORDS = frozenset(
    {"study", "studies", "research", "scholars", "historians", "authors", "article", "survey"}
)
_FOLIO = re.compile(r"\b(?:chapter|section|part|figure|fig|table|note|page|p|pp)\.?\s*\d+\b", re.I)
_CITE_TEXT = re.compile(r"\[\^[^\]\s]+\]|\([^()]*(?:1[5-9]|20)\d\d[^()]*\)")


@dataclass(frozen=True)
class ClaimDraft:
    claim_text: str
    marker: int | None
    start: int
    end: int
    section: str | None
    claim_kind: str  # cited, quoted, uncited-factual, primary-work, own-argument
    citations: tuple[Cite, ...]
    quotations: tuple[str, ...]
    locator: Locator | None
    source_key: str | None
    citation_key: str | None
    problems: tuple[str, ...]


def quotations_in(sentence: str) -> tuple[str, ...]:
    """Verbatim quotations of at least three words (shorter ones are scare quotes)."""
    out = []
    for sp in find_spans(sentence):
        if sp.type != "quotation" or sp.text.startswith(">") or sp.text[:1] not in ('"', "“"):
            continue
        inner = sp.text[1:-1].strip().rstrip(".,;:!?").strip()
        if len(tokens(inner)) >= MIN_QUOTE_WORDS:
            out.append(inner)
    return tuple(out)


def uncited_factual(sentence: str, names: Collection[str]) -> bool:
    """A sentence with no citation that nevertheless states a figure or a year, or reports what a
    source of the bibliography or a study says. `names` are the folded surnames of the
    bibliography; a capitalised word that is not one of them (a database, a place) is not a source."""
    bare = _CITE_TEXT.sub(" ", sentence)
    if re.search(r"\d", _FOLIO.sub(" ", bare)):
        return True
    words = re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", bare)
    folded = [fold(w) for w in words]
    reporting = lexicons().reporting
    if not any(w in reporting for w in folded):
        return False
    if any(w in _STUDY_WORDS for w in folded):
        return True
    return any(w[:1].isupper() and fold(w) in names for w in words)


def _kind(
    cites: Sequence[Cite],
    quotes: tuple[str, ...],
    marker: int | None,
    factual: bool,
    primary: Collection[str],
) -> str:
    if cites:
        if any(c.locator is not None and c.locator.type == "timecode" for c in cites) or any(
            c.source_key in primary for c in cites
        ):
            return "primary-work"
        return "quoted" if quotes else "cited"
    if marker is not None or factual or quotes:
        return "uncited-factual"
    return "own-argument"


def _problems(kind: str, cites: Sequence[Cite]) -> tuple[str, ...]:
    out = [p for c in cites for p in c.problems]
    if cites and any(c.source_key is not None and c.locator is None for c in cites):
        if kind == "primary-work":
            out.append("a claim about a primary work needs a locator in the work")
        else:
            out.append("no locator in the citation")
    return tuple(out)


def claims_from_draft(
    draft: Draft, refs: Sequence[Reference], *, primary: Collection[str] = ()
) -> list[ClaimDraft]:
    notes = note_cites(draft, refs)
    names = {t for r in refs for a in r.authors for t in surname_tokens(a.family)}
    out: list[ClaimDraft] = []
    for s in draft.sentences:
        out.append(_claim(s, refs, notes, names, primary))
    return out


def _claim(
    s: Sent,
    refs: Sequence[Reference],
    notes: dict[str, Cite],
    names: set[str],
    primary: Collection[str],
) -> ClaimDraft:
    cites = sentence_cites(s.text, refs, notes)
    quotes = quotations_in(s.text)
    factual = not cites and uncited_factual(s.text, names)
    kind = _kind(cites, quotes, s.marker, factual, primary)
    first = next((c for c in cites if c.source_key is not None), cites[0] if cites else None)
    return ClaimDraft(
        claim_text=s.text,
        marker=s.marker,
        start=s.start,
        end=s.end,
        section=s.section,
        claim_kind=kind,
        citations=tuple(cites),
        quotations=quotes,
        locator=first.locator if first else None,
        source_key=first.source_key if first else None,
        citation_key=first.draft_key if first else None,
        problems=_problems(kind, cites),
    )


def extract_claims(
    draft_text: str, refs: Sequence[Reference], *, primary: Collection[str] = ()
) -> list[ClaimDraft]:
    return claims_from_draft(parse_draft(draft_text), refs, primary=primary)
