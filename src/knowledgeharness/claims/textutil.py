"""Small text rules shared by the claim ledger's stages: tokens, stems and numbers.

Plain rules, no model. Lexicons (stopwords, number words, reporting verbs) are the rewrite
gate's own data files, loaded once.
"""

from __future__ import annotations

import re
from functools import cache

from knowledgeharness.rewrite.lexicon import Lexicons, load_lexicons
from knowledgeharness.rewrite.text import stem
from knowledgeharness.textnorm import fold

_HYPHEN_BREAK = re.compile(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)")
_TOKEN = re.compile(r"[a-z0-9]+")
_NUMBER = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![\w])")
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)?")
_FOLIO_WORD = re.compile(
    r"\b(?:chapter|section|part|figure|fig|table|note|page|p|pp)\.?\s*\d+\b", re.I
)


@cache
def lexicons() -> Lexicons:
    return load_lexicons()


def tokens(text: str) -> list[str]:
    """Folded letter-and-digit tokens; a hyphen at a line end is joined ("bis-\\ncuit")."""
    return _TOKEN.findall(fold(_HYPHEN_BREAK.sub("", text)))


def stems(text: str) -> set[str]:
    stop = lexicons().stopwords
    return {stem(t) for t in tokens(text) if t not in stop and not t.isdigit() and len(t) > 1}


def numbers_in(text: str) -> list[tuple[str, str]]:
    """`(as written, normalised)` for each number in `text`: digits (commas removed) and single
    number words. "one" is not read as a number: it is mostly a pronoun."""
    text = _FOLIO_WORD.sub(" ", text)
    out: list[tuple[int, str, str]] = []
    for m in _NUMBER.finditer(text):
        out.append((m.start(), m.group(1), m.group(1).replace(",", "")))
    cardinals = lexicons().cardinals
    for m in _WORD.finditer(text):
        w = fold(m.group()).strip("'")
        if w in cardinals and w != "one":
            out.append((m.start(), m.group(), str(cardinals[w])))
    return [(a, b) for _p, a, b in sorted(out)]


def number_set(text: str) -> set[str]:
    return {n for _s, n in numbers_in(text)}
