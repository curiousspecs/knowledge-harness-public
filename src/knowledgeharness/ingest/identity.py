"""GATE-IDENTITY: the file's own front matter against what its name claims (step 4).

VERIFIED: at least two fields compare and none disagrees. MISMATCH: any compared field
disagrees; every disagreement is named. UNVERIFIABLE: the name makes no claim, the file has no
front matter, or fewer than two fields compare. An UNVERIFIABLE item is still catalogued from
what the file says; a MISMATCH is held.
"""

from __future__ import annotations

from dataclasses import dataclass

from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.ingest.names import NameClaim, parse_name
from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.textnorm import (
    THRESHOLDS,
    normalise_doi,
    same_surname,
    title_or_main_similarity,
)

VERIFIED, MISMATCH, UNVERIFIABLE = "VERIFIED", "MISMATCH", "UNVERIFIABLE"


@dataclass(frozen=True)
class Identity:
    verdict: str
    reasons: tuple[str, ...]
    claim: NameClaim | None
    front: FrontMatter


def _claim_doi(claim: NameClaim) -> str | None:
    if claim.ident and claim.ident.startswith("10."):
        return normalise_doi(claim.ident.replace("_", "/", 1))
    return None


def identity_verdict(claim: NameClaim | None, front: FrontMatter) -> tuple[str, tuple[str, ...]]:
    if claim is None:
        return UNVERIFIABLE, ("the name makes no claim to compare (not in the library form)",)
    if front.empty:
        return UNVERIFIABLE, ("the file has no front matter to read",)
    compared = 0
    problems: list[str] = []
    if claim.surnames and front.authors:
        compared += 1
        if not all(any(same_surname(c, f) for f in front.authors) for c in claim.surnames):
            problems.append(
                f"name gives author {', '.join(claim.surnames)}; "
                f"the file says {', '.join(front.authors)}"
            )
    if claim.year and front.year:
        compared += 1
        if claim.year != front.year:
            problems.append(f"name gives {claim.year}; the file says {front.year}")
    if claim.title and front.title:
        compared += 1
        if title_or_main_similarity(claim.title, front.title) < THRESHOLDS.possible:
            problems.append(f"name gives the title {claim.title!r}; the file says {front.title!r}")
    named, stated = _claim_doi(claim), normalise_doi(front.doi)
    if named and stated:
        compared += 1
        if named != stated:
            problems.append(f"name gives DOI {named}; the file says {stated}")
    if problems:
        return MISMATCH, tuple(problems)
    if compared >= 2:
        return VERIFIED, (f"{compared} fields agree with the file's own front matter",)
    return UNVERIFIABLE, (f"only {compared} field comparable between the name and the file",)


def check_identity(doc: Document, front: FrontMatter) -> Identity:
    claim = parse_name(doc.name)
    verdict, reasons = identity_verdict(claim, front)
    return Identity(verdict, reasons, claim, front)
