"""Layer 0 and the lint: T-KH-10 (KH-10). Protected spans survive a rewrite byte for byte.

Scored on `fixtures/spans-01` (unseen). The scorer, `rg_truth`, is the only reader of the labels.
"""

from __future__ import annotations

import pytest
from helpers import report
from helpers_rg import SPANS_DOC, sha
from rg_truth import load_lint_phrases, load_not_spans, load_span_truth

from knowledgeharness.rewrite import spans as spans_mod
from knowledgeharness.rewrite.lint import lint
from knowledgeharness.rewrite.spans import (
    PROTECTED_TYPES,
    REPORTED_TYPES,
    find_spans,
    protect,
)
from knowledgeharness.scoring import Rate

DOC = SPANS_DOC.read_text(encoding="utf-8")


def _covers(found_start: int, found_end: int, s: int, e: int) -> bool:
    return found_start <= s and found_end >= e


def test_every_labelled_span_is_found_with_its_type() -> None:
    truth = load_span_truth()
    found = find_spans(DOC)
    exact = covered = 0
    for t in truth:
        same = [f for f in found if f.type == t.type]
        if any((f.start, f.end) == (t.start_char, t.end_char) for f in same):
            exact += 1
        if any(_covers(f.start, f.end, t.start_char, t.end_char) for f in same):
            covered += 1
    report("spans found with the right type, extent equal", Rate(exact, len(truth)))
    report("spans found with the right type, extent covering", Rate(covered, len(truth)))
    assert covered == len(truth)


def test_things_that_look_like_spans_are_not_reported() -> None:
    found = find_spans(DOC)
    for text in load_not_spans():
        at = DOC.index(text)
        hits = [
            f for f in found if f.start < at + len(text) and f.end > at and f.type != "quotation"
        ]
        # a look-alike may sit inside a larger real span; it must not be a span of its own
        assert not [f for f in hits if f.text.strip() == text.strip()], text
    assert not [f for f in found if f.type == "math" and "$5" in f.text]


def test_tables_and_maths_are_reported_apart_from_the_five_protected_types() -> None:
    assert set(PROTECTED_TYPES) == {"front_matter", "code", "link", "quotation", "citation"}
    assert set(REPORTED_TYPES) == {"table", "math"}
    counts = {t: sum(1 for f in find_spans(DOC) if f.type == t) for t in REPORTED_TYPES}
    assert counts == {"table": 1, "math": 2}


def test_unrelated_prose_is_not_protected() -> None:
    p = protect(DOC)
    assert "kh check" not in p.masked  # inline code is gone from what the rewriter sees
    assert "small-gauge exhibition" in p.masked  # prose is left for the rewriter


def _hostile(masked: str) -> str:
    out = masked.replace("delve into", "examine").replace("rich tapestry", "variety")
    out = out.replace("It is important to note that", "Note that")
    return out.replace("\n\n", "\n\n")


def test_five_of_five_span_types_are_byte_identical_after_a_rewrite() -> None:
    p = protect(DOC)
    restored = p.restore(_hostile(p.masked))
    assert restored.problems == []
    after = restored.text
    assert after != DOC  # the prose did change
    identical = 0
    types = set()
    for s in find_spans(DOC):
        if s.text in after and sha(s.text) == sha(after[after.index(s.text) :][: len(s.text)]):
            identical += 1
            types.add(s.type)
    report("protected spans byte-identical after rewrite", Rate(identical, len(find_spans(DOC))))
    assert identical == len(find_spans(DOC))
    assert set(PROTECTED_TYPES) <= types
    assert spans_mod.span_problems(DOC, after) == []


def test_identity_rewrite_returns_the_file_byte_for_byte() -> None:
    p = protect(DOC)
    assert p.restore(p.masked).text == DOC


def test_a_placeholder_the_rewriter_drops_duplicates_or_mangles_is_reported() -> None:
    p = protect(DOC)
    ph = p.spans[0].placeholder
    for broken, reason in (
        (p.masked.replace(ph, ""), "missing"),
        (p.masked + " " + ph, "duplicated"),
        (p.masked.replace(ph, ph[:-1]), "missing"),
    ):
        got = p.restore(broken)
        assert any(pr.reason == reason and pr.placeholder == ph for pr in got.problems), reason


def test_changed_bytes_are_found_whatever_the_cause() -> None:
    # fault F5: line endings, byte-order mark, non-breaking space swapped for a space
    crlf = DOC.replace("\n", "\r\n")
    assert spans_mod.span_problems(DOC, crlf), "CRLF"
    assert spans_mod.span_problems(DOC, "\ufeff" + DOC) == [], (
        "a BOM outside every span changes no span"
    )
    assert "\u00a0" in DOC
    assert spans_mod.span_problems(DOC, DOC.replace("\u00a0", " ")), (
        "a non-breaking space turned into a space"
    )
    altered = DOC.replace("(Varnholt 2011, 12)", "(Varnholt 2011, 21)")
    assert [p.type for p in spans_mod.span_problems(DOC, altered)] == ["citation"]
    link = DOC.replace("small-gauge?ref=a&b=2", "small-gauge?ref=a")
    assert "link" in {p.type for p in spans_mod.span_problems(DOC, link)}
    quote = DOC.replace("the lamp set the length", "the lamp fixed the length")
    assert "quotation" in {p.type for p in spans_mod.span_problems(DOC, quote)}
    front = DOC.replace('author: "A. Fixture"', 'author: "B. Fixture"')
    assert "front_matter" in {p.type for p in spans_mod.span_problems(DOC, front)}


def test_lint_is_detect_only_and_leaves_spans_alone() -> None:
    before = SPANS_DOC.read_bytes()
    findings = lint(DOC)
    assert SPANS_DOC.read_bytes() == before
    plain, inside = load_lint_phrases()
    found = {f.phrase.lower() for f in findings}
    caught = sum(1 for p in plain if p.lower() in found)
    report("lint phrases in plain prose reported", Rate(caught, len(plain)))
    assert caught == len(plain)
    for f in findings:
        for s in find_spans(DOC):
            assert not (s.start <= f.start < s.end), f"{f.phrase} reported inside a {s.type} span"
    assert len(inside) == 4
    # every reported phrase sits in prose: the four inside protected spans are not reported
    assert len(findings) == len(plain)


def test_frozen_words_become_placeholders_when_asked() -> None:
    text = "The effect may rise. Most sites agree."
    p = protect(text, freeze=True)
    assert "may" not in p.masked and "Most" not in p.masked
    assert p.restore(p.masked).text == text
    assert protect(text).masked == text


@pytest.mark.parametrize("bad", ["<<KH-P0001>>"])
def test_text_that_already_holds_a_placeholder_is_refused(bad: str) -> None:
    with pytest.raises(ValueError):
        protect("a " + bad + " b")
