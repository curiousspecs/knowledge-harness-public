"""The page verdict (increment I2): what a page's text says about the read, from the text alone.

LOW and GARBLED are kept apart; BLANK needs no text and no ink; a language the garble test is
not calibrated for never gets GARBLED; the file's status follows from the page verdicts. These
tests need no OCR engine.
"""

from __future__ import annotations

import pytest
from ocr_rig import GOOD_TEXT, JUNK_TEXT

from knowledgeharness.ingest.ocr import quality
from knowledgeharness.ingest.ocr.quality import (
    BLANK,
    ERROR,
    GARBLED,
    LOW,
    OK,
    assess,
    file_status,
    is_good_token,
    lang_is_latin,
    tokens,
)

GOOD_WORDS = [
    "harbour", "Tuesday", "keeper's", "well-known", "I", "a", "A", "1st", "2nd", "5mm",
    "UK", "NATO", "McDonald", "unevenly", "strengths", "rhythm", "(lamp)", "pier,", "“board”",
    "café", "naïve", "Müller", "state-of-the-art",
]  # fmt: skip
JUNK_WORDS = [
    "xqzv", "brtlkj", "wvnxzt", "qwrtpsd", "tHe", "lllamp", "aaargh", "l0ve", "b4d", "x",
    "ʭʮʯ", "bcdfgh", "Eeeeeee", "AbCdEf",
]  # fmt: skip


def test_good_and_junk_words_are_told_apart() -> None:
    wrong = [w for w in GOOD_WORDS if not is_good_token(w)]
    wrong += [w for w in JUNK_WORDS if is_good_token(w)]
    assert not wrong, f"misjudged: {wrong}"
    total = len(GOOD_WORDS) + len(JUNK_WORDS)
    print(f"words judged right: {total}/{total}")


def test_greek_words_are_good_in_greek_and_junk_when_scripts_mix() -> None:
    assert is_good_token("φύλακας", latin=False)
    assert is_good_token("ο", latin=False)  # a one-letter Greek word
    assert not is_good_token("φύλakας", latin=False)  # Latin letters inside a Greek word
    assert not is_good_token("αααααα", latin=False)


def test_tokens_are_the_pieces_with_a_letter() -> None:
    assert tokens("In 1894 , the lamp  — 12 — was lit.") == ["In", "the", "lamp", "was", "lit."]


def test_language_families() -> None:
    assert lang_is_latin("eng") and lang_is_latin("fra+deu")
    assert not lang_is_latin("ell") and not lang_is_latin("eng+ell") and not lang_is_latin("Greek")


def test_a_page_of_prose_is_ok() -> None:
    q = assess(GOOD_TEXT, lang="eng", ink=0.05)
    assert q.verdict == OK and q.ratio == 1.0 and q.tokens == len(GOOD_TEXT.split())


def test_a_page_of_junk_is_garbled_and_not_low() -> None:
    q = assess(JUNK_TEXT, lang="eng", ink=0.05)
    assert (
        q.verdict == GARBLED and q.tokens >= quality.MIN_TOKENS and q.ratio < quality.MIN_GOOD_RATIO
    )


def test_a_short_clean_page_is_low_and_not_garbled() -> None:
    q = assess("Ledger of the North Mole Lamp kept for the Harbour Board", lang="eng", ink=0.02)
    assert q.verdict == LOW and q.ratio == 1.0


def test_low_and_garbled_are_apart_at_the_boundary() -> None:
    fourteen = " ".join(["lamp"] * 14)
    fifteen = " ".join(["lamp"] * 15)
    assert assess(fourteen, lang="eng", ink=0.02).verdict == LOW
    assert assess(fifteen, lang="eng", ink=0.02).verdict == OK
    junk14 = " ".join(["qzxv"] * 14)
    assert assess(junk14, lang="eng", ink=0.02).verdict == LOW  # too short to call garbled
    junk15 = " ".join(["qzxv"] * 15)
    assert assess(junk15, lang="eng", ink=0.02).verdict == GARBLED


def test_ratio_threshold() -> None:
    # 9 good of 15 = 0.60 is OK; 8 good of 15 = 0.53 is garbled
    nine = " ".join(["lamp"] * 9 + ["qzxv"] * 6)
    eight = " ".join(["lamp"] * 8 + ["qzxv"] * 7)
    assert assess(nine, lang="eng", ink=0.02).verdict == OK
    assert assess(eight, lang="eng", ink=0.02).verdict == GARBLED


def test_blank_needs_no_tokens_and_no_ink() -> None:
    assert assess("", lang="eng", ink=0.0).verdict == BLANK
    assert assess("", lang="eng", ink=0.0001).verdict == BLANK
    assert assess("", lang="eng", ink=0.03).verdict == LOW  # ink and no text is not blank
    assert assess("12 — 34", lang="eng", ink=0.0).verdict == BLANK  # numbers are not tokens
    assert assess("", lang="eng", ink=None).verdict == BLANK  # a text-layer page with no text


def test_a_language_the_test_is_not_calibrated_for_is_never_garbled() -> None:
    assert assess(JUNK_TEXT, lang="fra", ink=0.05).verdict == LOW
    greek_junk = " ".join(["φaκx"] * 20)
    assert assess(greek_junk, lang="ell", ink=0.05).verdict == LOW


def test_a_greek_page_is_judged_by_greek_words() -> None:
    text = (
        "Η επιτροπή του λιμένα συνεδρίασε την Τρίτη για να εξετάσει την κατάσταση του φάρου "
        "και ο φύλακας ανέφερε ότι το λάδι έκαιγε άνισα"
    )
    assert assess(text, lang="ell", ink=0.05).verdict == OK


@pytest.mark.parametrize(
    ("verdicts", "status"),
    [
        ([OK, OK, OK, OK], "ocr_complete"),
        ([OK, BLANK, LOW, OK, OK], "ocr_complete"),  # one low page in four non-blank
        ([OK, LOW, LOW, OK], "ocr_suspect"),  # two in four: more than a quarter
        ([OK, OK, GARBLED, OK], "ocr_suspect"),
        ([OK, ERROR, OK], "ocr_suspect"),
        ([BLANK, BLANK], "ocr_complete"),
    ],
)
def test_file_status(verdicts: list[str], status: str) -> None:
    assert file_status(verdicts) == status
