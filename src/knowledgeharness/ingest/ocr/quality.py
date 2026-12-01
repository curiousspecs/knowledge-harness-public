"""The page verdict, from the page's text alone (docs/spec/ocr.md, "The verdict").

LOW (too little text, or text that is mostly not words in a language the garble test is not
calibrated for) and GARBLED (enough text, mostly not words, English) are kept apart. Starting
values (15 tokens, a good-word ratio of 0.55) are the ones the owner's earlier OCR chain used
(the ingestion chain's quality measures); they have not been calibrated on this build's own pages.
"""

from __future__ import annotations

import itertools
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from knowledgeharness.ingest.ocr.engine import Recognition

OK, LOW, GARBLED, BLANK, ERROR = "OK", "LOW", "GARBLED", "BLANK", "ERROR"
MIN_TOKENS = 15
MIN_GOOD_RATIO = 0.55
BLANK_INK = 0.0005  # share of dark pixels under which a page with no text is blank
LOW_SHARE = 0.25  # more than this share of non-blank pages LOW makes a file suspect
MIN_WORD_CONF = 60.0  # a word the engine is less sure of than this is not counted as good

LATIN_LANGS = frozenset(
    {
        "eng",
        "fra",
        "deu",
        "spa",
        "ita",
        "por",
        "nld",
        "lat",
        "cat",
        "dan",
        "nor",
        "swe",
        "fin",
        "pol",
        "ces",
        "slk",
        "hun",
        "ron",
        "hrv",
        "slv",
        "tur",
        "isl",
        "gle",
        "cym",
        "eus",
        "glg",
        "est",
        "lav",
        "lit",
        "sqi",
        "afr",
        "ind",
        "msa",
        "vie",
        "swa",
        "ltz",
        "mlt",
        "bos",
    }
)
GARBLE_LANGS = frozenset({"eng"})

_EDGE = " .,;:!?()[]{}\"'“”‘’«»—–-…*/\\|<>_"
_SUFFIXED = re.compile(r"^\d+(st|nd|rd|th|s|mm|cm|km|kg|ft|m)$", re.I)
_VOWELS = set("aeiouy")


def lang_is_latin(lang: str) -> bool:
    """True only when every language named is a known Latin-script one."""
    parts = [p for p in lang.split("+") if p]
    return bool(parts) and all(p in LATIN_LANGS for p in parts)


def tokens(text: str) -> list[str]:
    """The whitespace-separated pieces that contain a letter."""
    return [t for t in text.split() if any(c.isalpha() for c in t)]


def _script(ch: str) -> str:
    name = unicodedata.name(ch, "")
    return name.split()[0] if name else "UNKNOWN"


def _plain(ch: str) -> str:
    return unicodedata.normalize("NFD", ch)[0].lower()


def _part_is_word(part: str) -> bool:
    if not part:
        return True
    if len(part) > 25 or not all(c.isalpha() for c in part):
        return False
    if any(_script(c) != "LATIN" for c in part):
        return False
    if len(part) == 1:
        return part in "aAI"
    body = part[2:] if part.startswith("Mc") and len(part) > 3 else part
    if any(a.islower() and b.isupper() for a, b in itertools.pairwise(body)):
        return False
    low = [_plain(c) for c in part]
    if any(low[i] == low[i + 1] == low[i + 2] for i in range(len(low) - 2)):
        return False
    if part.isupper() and len(part) <= 5:
        return True  # an acronym, with or without a vowel
    if not any(c in _VOWELS for c in low):
        return False
    run = 0
    for c in low:
        run = 0 if c in _VOWELS else run + 1
        if run >= 6:
            return False
    return True


def _latin_token(core: str) -> bool:
    if _SUFFIXED.match(core):
        return True
    head, *tails = re.split(r"['’]", core)
    if any(not (t.isalpha() and len(t) <= 3 and _script(t[0]) == "LATIN") for t in tails if t):
        return False
    parts = [p for p in re.split(r"[-–]", head)]
    return any(parts) and all(_part_is_word(p) for p in parts)


def is_good_token(token: str, *, latin: bool = True) -> bool:
    """Does `token` look like a word of the page's script?"""
    core = token.strip(_EDGE)
    if not core:
        return False
    if latin:
        return _latin_token(core)
    letters = [c for c in core if c.isalpha()]
    if len(letters) != len(core.replace("-", "").replace("'", "").replace("’", "")):
        return False  # a digit or a symbol inside the word
    if len({_script(c) for c in letters}) != 1:
        return False
    return not re.search(r"(.)\1{3}", core.lower())


def is_blank(token_count: int, ink: float | None) -> bool:
    return token_count == 0 and (ink is None or ink < BLANK_INK)


def garbled_applies(lang: str) -> bool:
    """GARBLED is only called where the word test is calibrated (English)."""
    parts = [p for p in lang.split("+") if p]
    return bool(parts) and all(p in GARBLE_LANGS for p in parts)


@dataclass(frozen=True)
class Quality:
    verdict: str
    tokens: int
    good: int
    ratio: float


def verdict_for(token_count: int, good: int, ink: float | None, lang: str) -> str:
    if is_blank(token_count, ink):
        return BLANK
    if token_count < MIN_TOKENS:
        return LOW
    if good / token_count < MIN_GOOD_RATIO:
        return GARBLED if garbled_applies(lang) else LOW
    return OK


def assess(text: str, *, lang: str, ink: float | None) -> Quality:
    latin = lang_is_latin(lang)
    toks = tokens(text)
    good = sum(1 for t in toks if is_good_token(t, latin=latin))
    ratio = good / len(toks) if toks else 0.0
    return Quality(verdict_for(len(toks), good, ink, lang), len(toks), good, ratio)


def assess_read(read: Recognition, *, lang: str, ink: float | None) -> Quality:
    """As `assess`, but a word the engine read with low confidence is not good even if its shape
    is: an upside-down page reads as short, word-shaped junk that the engine is unsure of."""
    latin = lang_is_latin(lang)
    words = [w for w in read.words if any(c.isalpha() for c in w.text)]
    good = sum(1 for w in words if w.conf >= MIN_WORD_CONF and is_good_token(w.text, latin=latin))
    ratio = good / len(words) if words else 0.0
    return Quality(verdict_for(len(words), good, ink, lang), len(words), good, ratio)


def file_status(verdicts: Sequence[str]) -> str:
    """`ocr_suspect` when any page is GARBLED or ERROR, or more than a quarter of the non-blank
    pages are LOW; otherwise `ocr_complete`."""
    if any(v in (GARBLED, ERROR) for v in verdicts):
        return "ocr_suspect"
    non_blank = [v for v in verdicts if v != BLANK]
    if non_blank and sum(1 for v in non_blank if v == LOW) / len(non_blank) > LOW_SHARE:
        return "ocr_suspect"
    return "ocr_complete"
