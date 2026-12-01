from __future__ import annotations

from collections import Counter

from rg_truth import (
    CHANGE_CLASSES,
    check_pair_inputs_match,
    load_lint_phrases,
    load_not_spans,
    load_pair_truth,
    load_span_truth,
)

from knowledgeharness.paths import fixtures_root


def test_pair_truth_counts_and_classes() -> None:
    pairs = load_pair_truth()
    assert len(pairs) == 12
    faithful = [p for p in pairs.values() if p.faithful]
    changed = [p for p in pairs.values() if not p.faithful]
    assert len(faithful) == 4 and all(p.change is None for p in faithful)
    assert len(changed) == 8
    assert sorted(p.change for p in changed if p.change) == sorted(CHANGE_CLASSES)


def test_pair_inputs_match_blind_file() -> None:
    check_pair_inputs_match()


def test_span_truth_counts_and_offsets() -> None:
    spans = load_span_truth()
    counts = Counter(s.type for s in spans)
    assert len(spans) == 18
    assert sum(counts[t] for t in ("front_matter", "code", "link", "quotation", "citation")) == 15
    assert counts["math"] == 2 and counts["table"] == 1
    doc = (fixtures_root() / "spans-01" / "input" / "doc.md").read_text(encoding="utf-8")
    for s in spans:
        assert 0 <= s.start_char < s.end_char <= len(doc)
        assert s.start_byte < s.end_byte
        assert doc[s.start_char : s.end_char] == s.text


def test_negatives_and_lint_phrases() -> None:
    assert len(load_not_spans()) == 4
    plain, inside = load_lint_phrases()
    assert (len(plain), len(inside)) == (6, 4)
