# ruff: noqa: E501, RUF001, RUF002
"""Text rules shared by the reference port and the citation check (no imports from either).

Normalisation follows docs/re/claim-integrity/FINDINGS.md section 4, step 2: fold accents,
lowercase, strip markup and punctuation; surnames only; DOI lowercased without a URL prefix.
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from dataclasses import dataclass

_SPECIAL = {"ß": "ss", "æ": "ae", "œ": "oe", "ø": "o", "đ": "d", "ð": "d", "ł": "l", "ı": "i"}
_TAG = re.compile(r"<[^>]+>")
_LATEX_CMD = re.compile(r"\\[A-Za-z]+\*?")
_PARTICLES = frozenset(
    {"van", "von", "de", "der", "den", "di", "da", "du", "la", "le", "ter", "ten"}
)


@dataclass(frozen=True)
class Thresholds:
    """Title-similarity thresholds and the fixture they were fixed on (printed with every run)."""

    accept: float
    possible: float
    fixed_on: str


THRESHOLDS = Thresholds(
    accept=0.90,
    possible=0.75,
    fixed_on=(
        "starting values of the claim-integrity findings, section 4, checked on the "
        "fixtures/index-01 recordings: the best wrong candidate scores 0.77 and the fixture "
        "holds no accepted title match to calibrate on"
    ),
)


def fold(text: str) -> str:
    """Lowercase with accents removed: 'Porubčanská' -> 'porubcanska'."""
    out = []
    for ch in text.lower():
        if ch in _SPECIAL:
            out.append(_SPECIAL[ch])
            continue
        out.append(
            "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        )
    return "".join(out)


def normalise_title(title: str) -> str:
    """Markup, case, accents, punctuation, hyphenation and spacing removed: letters and digits only."""
    text = _LATEX_CMD.sub(" ", _TAG.sub(" ", title))
    return re.sub(r"[^a-z0-9]+", "", fold(text))


def title_similarity(a: str, b: str) -> float:
    """Ratio of the two normalised titles, 0.0 to 1.0 (1.0 when they normalise alike)."""
    na, nb = normalise_title(a), normalise_title(b)
    if not na or not nb:
        return 0.0
    return difflib.SequenceMatcher(None, na, nb, autojunk=False).ratio()


def main_title(title: str) -> str:
    """The title before its subtitle (first ': ' or ' - ' or ' – ' or ' — ')."""
    return re.split(r":\s|\s[-–—]+\s|[—–]", title, maxsplit=1)[0]


def has_subtitle(title: str) -> bool:
    return main_title(title) != title and bool(normalise_title(title[len(main_title(title)) :]))


def title_or_main_similarity(a: str, b: str) -> float:
    """Similarity, counting a missing or added subtitle as no difference."""
    best = title_similarity(a, b)
    if normalise_title(main_title(a)) == normalise_title(b) or normalise_title(
        a
    ) == normalise_title(main_title(b)):
        return max(best, 1.0)
    return best


def normalise_doi(raw: str | None) -> str | None:
    if raw is None:
        return None
    doi = raw.strip()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi, flags=re.IGNORECASE)
    doi = doi.strip().rstrip(".,;")
    return doi.lower() or None


def surname_tokens(name: str) -> frozenset[str]:
    tokens = [t for t in re.split(r"[^a-z]+", fold(name)) if t]
    kept = [t for t in tokens if t not in _PARTICLES]
    return frozenset(kept or tokens)


def same_surname(a: str, b: str) -> bool:
    ta, tb = surname_tokens(a), surname_tokens(b)
    return bool(ta) and bool(tb) and (ta <= tb or tb <= ta)
