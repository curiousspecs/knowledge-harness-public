"""GATE-DEDUP and the keeper-quality measure (ingestion step 3; docs/21 3.16).

Exact bytes always win. Otherwise: word-token Jaccard of the two texts, author-gated. At 0.80
or above the pair is a duplicate, from 0.42 to 0.80 a possible duplicate, below that new. An
image-only PDF has no text to compare: with no byte match it is `possible`, never `new`.
Between two copies of one work the keeper is the one with more pages, a fuller text layer, more
text per page and fewer words found nowhere in the other copy; nothing is deleted.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from knowledgeharness.ingest import pdfdoc
from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.ingest.names import parse_name
from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.textnorm import fold, same_surname

EXACT, DUPLICATE, POSSIBLE, NEW = "EXACT", "DUPLICATE", "POSSIBLE", "NEW"
DUPLICATE_AT = 0.80
POSSIBLE_AT = 0.42
MATERIALLY_MORE = 1.10  # more text per page by at least a tenth
_TOKEN = re.compile(r"[a-z]{3,}")
_COPY_SUFFIX = re.compile(r"\(\d+\)\.[^.]+$")


@dataclass(frozen=True)
class PairVerdict:
    kind: str
    jaccard: float
    gated: bool = True  # False: the text matched and the author did not
    reasons: tuple[str, ...] = ()


def body_tokens(doc: Document) -> frozenset[str]:
    return frozenset(_TOKEN.findall(fold(doc.text)))


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def same_bytes(a: Document, b: Document) -> bool:
    return bool(a.sha256) and a.sha256 == b.sha256 and a.size == b.size


def near_kind(score: float) -> str:
    if score >= DUPLICATE_AT:
        return DUPLICATE
    if score >= POSSIBLE_AT:
        return POSSIBLE
    return NEW


def _surnames(front: FrontMatter, name: str) -> tuple[str, ...]:
    if front.authors:
        return front.authors
    claim = parse_name(name)
    return claim.surnames if claim else ()


def author_gate(fa: FrontMatter, a: Document, fb: FrontMatter, b: Document) -> bool:
    """A content match counts only if the authors are not contradicted. An author nobody could
    read (a scan with no front matter and a name that says nothing) does not contradict."""
    sa, sb = _surnames(fa, a.name), _surnames(fb, b.name)
    if not sa or not sb:
        return True
    return any(same_surname(x, y) for x in sa for y in sb)


def classify_pair(a: Document, fa: FrontMatter, b: Document, fb: FrontMatter) -> PairVerdict:
    if same_bytes(a, b):
        return PairVerdict(EXACT, 1.0, reasons=("equal SHA-256",))
    if pdfdoc.image_only(a) or pdfdoc.image_only(b):
        return PairVerdict(
            POSSIBLE, 0.0, reasons=("image-only: no text to compare, so possible and never new",)
        )
    score = jaccard(body_tokens(a), body_tokens(b))
    kind = near_kind(score)
    if kind in (DUPLICATE, POSSIBLE) and not author_gate(fa, a, fb, b):
        return PairVerdict(
            NEW, score, gated=False, reasons=("the text matched; the authors differ",)
        )
    return PairVerdict(kind, score, reasons=(f"word-token Jaccard {score:.2f}",))


@dataclass(frozen=True)
class Quality:
    pages: int
    chars_per_page: float
    layer_pct: float
    size: int


def quality(doc: Document) -> Quality:
    chars = sum(len(p) for p in doc.pages)
    return Quality(
        doc.page_count,
        chars / doc.page_count if doc.page_count else 0.0,
        doc.layer.pct if doc.layer else 0.0,
        doc.size,
    )


def _unique_share(doc: Document, other: Document) -> float:
    mine = body_tokens(doc)
    return len(mine - body_tokens(other)) / len(mine) if mine else 0.0


def _is_copy_name(doc: Document) -> bool:
    return bool(_COPY_SUFFIX.search(doc.name))


def keeper_of(a: Document, b: Document) -> tuple[Document, Document, list[str]]:
    """(keeper, other, reasons): the measure, with the numbers behind it."""
    if same_bytes(a, b):
        keep, other = sorted((a, b), key=lambda d: (_is_copy_name(d), d.name))
        return keep, other, [f"byte-identical; {other.name!r} is the copy"]
    qa, qb = quality(a), quality(b)
    reasons = [
        f"{qa.pages} pages against {qb.pages}",
        f"{qa.chars_per_page:.0f} characters per page against {qb.chars_per_page:.0f}",
        f"text layer on {qa.layer_pct:.0f}% of pages against {qb.layer_pct:.0f}%",
    ]
    if qa.pages != qb.pages:
        a_wins = qa.pages > qb.pages
    elif abs(qa.layer_pct - qb.layer_pct) >= 1.0:
        a_wins = qa.layer_pct > qb.layer_pct
    elif qa.chars_per_page > qb.chars_per_page * MATERIALLY_MORE:
        a_wins = True
    elif qb.chars_per_page > qa.chars_per_page * MATERIALLY_MORE:
        a_wins = False
    else:
        ua, ub = _unique_share(a, b), _unique_share(b, a)
        reasons.append(f"words found nowhere in the other copy: {ua:.0%} against {ub:.0%}")
        if ua != ub:
            a_wins = ua < ub
        elif qa.size != qb.size:
            a_wins = qa.size > qb.size
        else:
            a_wins = a.name <= b.name
    return (a, b, reasons) if a_wins else (b, a, reasons)


def shelved_before(rows: Iterable[Mapping[str, Any]], sha256: str) -> Mapping[str, Any] | None:
    """The record of an earlier ingestion of exactly these bytes, if there is one."""
    for row in rows:
        if row.get("disposition") == "INGESTED" and row.get("sha256") == sha256:
            return row
    return None
