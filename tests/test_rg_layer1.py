"""Layer 1, deterministic comparison: T-KH-09 (KH-09), plus the metamorphic and abstain tests.

The planted changes follow the taxonomy of docs/re/rewrite-gate/FINDINGS.md section 8. The N1
rewrite pairs are scored by `rg_truth`, the only reader of the labels.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from helpers import report
from helpers_rg import NOTE_01
from rg_truth import load_pair_truth

from knowledgeharness.rewrite.compare import Layer1Result, compare
from knowledgeharness.rewrite.lexicon import LEXICON_DIR, LexiconError, load_lexicons
from knowledgeharness.scoring import Rate


def classes(res: Layer1Result) -> list[str]:
    return sorted(f.cls for f in res.findings)


# (class, before, after): one planted change each, rule-detectable (taxonomy rows 1 to 18, 21, 22)
PLANTS: list[tuple[str, str, str]] = [
    ("number", "The survey reached 37 libraries.", "The survey reached 73 libraries."),
    ("number", "The cut was 0.05 of the total.", "The cut was 0.5 of the total."),
    ("unit", "The sample weighed 5 mg.", "The sample weighed 5 g."),
    ("unit", "Turnout rose by 5 percent.", "Turnout rose by 5 percentage points."),
    ("date", "The society was founded in 1848.", "The society was founded in 1884."),
    ("date", "Cinemas spread in the 1920s.", "Cinemas spread in the 1930s."),
    ("hedge", "Reading may contribute to recall.", "Reading contributes to recall."),
    ("hedge", "Reading contributes to recall.", "Reading may contribute to recall."),
    ("attribution", "Smith shows that rents rose.", "Smith suggests that rents rose."),
    ("negation", "The effect did not replicate.", "The effect replicated."),
    ("negation", "The effect replicated.", "The effect did not replicate."),
    ("quantifier", "Some sites kept records.", "Most sites kept records."),
    ("quantifier", "All participants agreed.", "Many participants agreed."),
    ("number", "It held in two of the five sites.", "It held across sites."),
    ("attribution", "Smith argues that rents fell.", "Jones argues that rents fell."),
    ("attribution", "Smith argues that rents fell.", "Rents fell."),
    ("quotation", 'He called it "a modest gain" overall.', 'He called it "a modest rise" overall.'),
    ("quotation", 'He called it "a modest gain" overall.', "He called it a modest gain overall."),
    ("quotation", "He called it a modest gain overall.", 'He called it "a modest gain" overall.'),
    ("citation", "Rents rose (Smith 2011, 12).", "Rents rose."),
    ("citation", "Rents rose.", "Rents rose (Smith 2011, 12)."),
    ("citation", "Rents rose (Smith 2011, 12).", "Rents rose (Smith 2012, 12)."),
    ("citation", "Rents rose (Smith 2011, 12).", "Rents rose (Smith 2011, 21)."),
    ("causal", "Reading is associated with recall.", "Reading leads to recall."),
    ("causal", "Rents rose because wages rose.", "Rents rose and wages rose."),
    ("entity", "The lamp was lit in Rotterdam.", "The lamp was lit in Amsterdam."),
    ("order", "The mill closed, then the bank failed.", "The bank failed, then the mill closed."),
    (
        "dropped",
        "Rents rose in 2011. The council met in May. Wages fell.",
        "Rents rose in 2011. Wages fell.",
    ),
    (
        "added",
        "Rents rose in 2011. Wages fell.",
        "Rents rose in 2011. The council met in May. Wages fell.",
    ),
]


@pytest.mark.parametrize(("cls", "before", "after"), PLANTS)
def test_each_planted_change_is_reported_with_its_class(cls: str, before: str, after: str) -> None:
    res = compare(before, after)
    assert res.status == "ok", res.abstentions
    assert cls in classes(res), (cls, classes(res))
    for f in res.findings:
        assert f.verdict == "CHANGED"
        assert f.before_span is not None or f.after_span is not None


def test_a_planted_change_names_both_spans_and_a_direction() -> None:
    res = compare("Reading may contribute to recall.", "Reading contributes to recall.")
    f = next(f for f in res.findings if f.cls == "hedge")
    assert f.direction == "strengthened"
    assert "may" in (f.before_span or "")
    res = compare("Smith shows that rents rose.", "Smith suggests that rents rose.")
    assert any(f.direction == "weakened" for f in res.findings)


FAITHFUL = [
    ("It had some 215 members.", "It had about 215 members."),
    ("More than 1,000 people answered.", "Over 1,000 people answered."),
    ("Rents rose because wages rose.", "Because wages rose, rents rose."),
    ("The board started the project in 1999.", "The project was begun by the board in 1999."),
    ("A questionnaire was answered by 40 adults.", "Forty adults answered a questionnaire."),
    ("Smith argues that rents fell.", "Rents fell, Smith argues."),
]


@pytest.mark.parametrize(("before", "after"), FAITHFUL)
def test_faithful_rewrites_raise_nothing(before: str, after: str) -> None:
    res = compare(before, after)
    assert res.status == "ok", res.abstentions
    assert res.findings == [], [(f.cls, f.before_span, f.after_span) for f in res.findings]


TEXT = (
    "The mill closed in 1848. Smith argues that 12 families left (Smith 2011, 12). "
    'Some said "it was the end". Rents rose because wages fell.'
)


def test_identity_rewrite_gives_zero_findings() -> None:
    res = compare(TEXT, TEXT)
    assert res.status == "ok"
    assert res.findings == []
    assert res.abstentions == []


def test_digit_to_word_gives_zero_findings() -> None:
    for before, after in [
        ("There were 3 studies.", "There were three studies."),
        ("It reached 12 sites.", "It reached twelve sites."),
        ("About 21 men came.", "About twenty-one men came."),
        ("It was the 1st attempt.", "It was the first attempt."),
        ("It cost 1,000 pounds.", "It cost one thousand pounds."),
        ("It fell by 50%.", "It fell by 50 percent."),
    ]:
        res = compare(before, after)
        assert res.status == "ok", (before, res.abstentions)
        assert res.findings == [], (
            before,
            [(f.cls, f.before_span, f.after_span) for f in res.findings],
        )


def test_two_reordered_sentences_give_one_order_finding() -> None:
    a = "The mill closed in 1848."
    b = "The bank failed soon after."
    c = "Rents rose across the town."
    res = compare(f"{a} {b} {c}", f"{a} {c} {b}")
    assert classes(res) == ["order"]


def test_split_and_merged_sentences_align_as_groups() -> None:
    res = compare(
        "The mill closed in 1848 and the bank failed in 1851.",
        "The mill closed in 1848. The bank failed in 1851.",
    )
    assert res.status == "ok" and res.findings == []
    assert len(res.groups) == 1
    res = compare(
        "The mill closed in 1848. The bank failed in 1851.",
        "The mill closed in 1848 and the bank failed in 1851.",
    )
    assert res.status == "ok" and res.findings == []


def test_a_citation_that_moves_to_another_sentence_is_moved_not_unchanged() -> None:
    before = "Rents rose in the town (Smith 2011, 12). Wages fell in the mills."
    after = "Rents rose in the town. Wages fell in the mills (Smith 2011, 12)."
    res = compare(before, after)
    cites = [f for f in res.findings if f.cls == "citation"]
    assert cites and all(f.direction == "moved" for f in cites)


def test_a_restructured_passage_abstains_and_goes_to_the_human() -> None:
    before = "Rents rose in 1848. Wages fell in 1851. The mill closed in 1860."
    after = "Nothing of the sort is recorded. A different matter altogether concerns gardens."
    res = compare(before, after)
    assert res.status == "ABSTAIN"
    assert any("alignment" in a.reason for a in res.abstentions)
    assert res.findings == []


def test_text_not_in_a_covered_language_abstains() -> None:
    before = (
        "De molen sloot in 1848 na een lange periode van achteruitgang. De bank ging failliet "
        "en de eigenaar vertrok naar de stad, waar hij nooit meer werkte."
    )
    res = compare(before, "De bank ging failliet in 1851, en de eigenaar vertrok naar de stad.")
    assert res.status == "ABSTAIN"
    assert any("language" in a.reason for a in res.abstentions)


def test_a_unit_that_is_mostly_maths_or_code_abstains() -> None:
    before = "```\nx = 1\ny = 2\nz = x + y\n```\nIt sums."
    after = "```\nx = 1\ny = 2\nz = x + y\n```\nIt adds."
    res = compare(before, after)
    assert res.status == "ABSTAIN"
    assert any("mostly" in a.reason for a in res.abstentions)


def test_extraction_that_crashes_is_an_abstention_never_a_pass(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import knowledgeharness.rewrite.extract as ex

    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(ex, "extract_numbers", boom)
    res = compare("It reached 12 sites.", "It reached 13 sites.")
    assert res.status == "ABSTAIN"
    assert any("extraction failed" in a.reason for a in res.abstentions)


def test_known_limit_a_flipped_comparison_has_no_layer_1_finding() -> None:
    # taxonomy row 19 is for layer 2; layer 1 does not see it, so the diff view must (layer 3)
    res = compare("Wages were higher than rents.", "Wages were lower than rents.")
    assert res.findings == []
    assert res.status == "ok"


# --- lexicons ------------------------------------------------------------------------------


def test_removing_a_lexicon_file_makes_the_layer_abstain(tmp_path: Path) -> None:
    lex = tmp_path / "lexicons"
    shutil.copytree(LEXICON_DIR, lex)
    (lex / "hedges.json").unlink()
    with pytest.raises(LexiconError):
        load_lexicons(lex)
    res = compare("Reading may help.", "Reading helps.", lexicons_dir=lex)
    assert res.status == "ABSTAIN"
    assert any("lexicon" in a.reason for a in res.abstentions)
    assert res.findings == []


def test_an_emptied_or_unparseable_lexicon_is_refused(tmp_path: Path) -> None:
    for content in ("[]", "{}", "not json"):
        lex = tmp_path / content.replace("{", "o").replace("[", "a").replace(" ", "_")
        shutil.copytree(LEXICON_DIR, lex)
        (lex / "negation.json").write_text(content, encoding="utf-8")
        with pytest.raises(LexiconError):
            load_lexicons(lex)


def test_every_lexicon_file_is_valid_json_with_entries() -> None:
    files = sorted(LEXICON_DIR.glob("*.json"))
    assert len(files) >= 8
    for f in files:
        assert json.loads(f.read_text(encoding="utf-8")), f.name


# --- T-KH-09 on N1 ---------------------------------------------------------------------------

REQUIRED = {"number", "hedge", "citation", "quotation"}  # the four the SRS names


def _score() -> tuple[dict[str, bool], int, int]:
    truth = load_pair_truth()
    caught: dict[str, bool] = {}
    false_alarms = clean = 0
    blind = [
        json.loads(line)
        for line in (NOTE_01 / "rewrite-pairs.blind.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    for row in blind:
        t = truth[row["id"]]
        res = compare(row["original"], row["rewrite"])
        if t.faithful:
            clean += 1
            false_alarms += 1 if res.findings else 0
        else:
            assert t.change is not None
            hit = res.status == "ok" and any(f.cls == t.change for f in res.findings)
            caught[t.change] = hit
    return caught, false_alarms, clean


def test_n1_rewrite_pairs_the_four_srs_plants_are_all_reported() -> None:
    caught, false_alarms, clean = _score()
    required = Rate(sum(caught[c] for c in REQUIRED), len(REQUIRED))
    others = Rate(
        sum(v for c, v in caught.items() if c not in REQUIRED), len(caught) - len(REQUIRED)
    )
    report("T-KH-09 required plants (number, hedge, citation, quote) caught", required)
    report("T-KH-09 other plants caught (a miss is a recorded limit)", others)
    report("T-KH-09 faithful pairs with any finding (false alarms)", Rate(false_alarms, clean))
    missed = sorted(c for c, v in caught.items() if not v)
    print("T-KH-09 missed classes:", missed or "none")
    assert all(caught[c] for c in REQUIRED), missed
