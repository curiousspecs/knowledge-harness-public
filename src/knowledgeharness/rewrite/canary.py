"""The gate's own canary: planted changes it must catch before each run (FINDINGS 7.6 rule 1).

If a layer misses any plant, that layer reports ABSTAIN for the whole run and the run says
which plant it missed. A layer that cannot even load its lexicons has missed them all.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.rewrite import spans as spans_mod
from knowledgeharness.rewrite.compare import compare
from knowledgeharness.rewrite.spans import protect

# (class, before, after): one planted change each, one per rule-detectable class
LAYER1_PLANTS: list[tuple[str, str, str]] = [
    ("number", "The survey reached 37 libraries.", "The survey reached 73 libraries."),
    ("unit", "The sample weighed 5 mg.", "The sample weighed 5 g."),
    ("date", "The society was founded in 1848.", "The society was founded in 1884."),
    ("hedge", "Reading may contribute to recall.", "Reading contributes to recall."),
    ("hedge", "Reading contributes to recall.", "Reading may contribute to recall."),
    ("attribution", "Smith shows that rents rose.", "Smith suggests that rents rose."),
    ("attribution", "Smith argues that rents fell.", "Rents fell."),
    ("negation", "The effect did not replicate.", "The effect replicated."),
    ("quantifier", "Some sites kept records.", "Most sites kept records."),
    ("quantifier", "All participants agreed.", "Many participants agreed."),
    ("quotation", 'He called it "a modest gain" overall.', 'He called it "a modest rise" overall.'),
    ("quotation", 'He called it "a modest gain" overall.', "He called it a modest gain overall."),
    ("citation", "Rents rose (Smith 2011, 12).", "Rents rose."),
    ("citation", "Rents rose.", "Rents rose (Smith 2011, 12)."),
    ("citation", "Rents rose (Smith 2011, 12).", "Rents rose (Smith 2012, 12)."),
    ("causal", "Reading is associated with recall.", "Reading leads to recall."),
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

_DOC = (
    '---\ntitle: "A"\n---\n\nSee [the page](https://a.example.org/x?y=1) and `code here`. '
    'She said "the lamp is lit" (Smith 2011, 12).\n'
)
LAYER0_PLANTS: list[tuple[str, str, str]] = [
    ("quotation", '"the lamp is lit"', '"the lamp is dim"'),
    ("link", "https://a.example.org/x?y=1", "https://a.example.org/x?y=2"),
    ("citation", "(Smith 2011, 12)", "(Smith 2011, 21)"),
    ("front_matter", 'title: "A"', 'title: "B"'),
    ("code", "`code here`", "`code there`"),
]


@dataclass(frozen=True)
class CanaryResult:
    layers: dict[str, str] = field(default_factory=dict)
    missed: list[str] = field(default_factory=list)
    planted: int = 0


def canary_problems(lexicons_dir: Path | None = None) -> tuple[list[str], list[str]]:
    """(layer 0 misses, layer 1 misses): the plants each layer failed to report."""
    miss0: list[str] = []
    for typ, old, new in LAYER0_PLANTS:
        problems = spans_mod.span_problems(_DOC, _DOC.replace(old, new))
        if typ not in {p.type for p in problems}:
            miss0.append(f"{typ}: planted change not reported")
    p = protect(_DOC)
    if not p.spans or not p.restore(p.masked.replace(p.spans[0].placeholder, "")).problems:
        miss0.append("placeholder: a dropped placeholder was not reported")
    miss1: list[str] = []
    for cls, before, after in LAYER1_PLANTS:
        res = compare(before, after, lexicons_dir=lexicons_dir)
        if res.status != "ok":
            reason = res.abstentions[0].reason if res.abstentions else "abstained"
            miss1.append(f"{cls}: layer abstained on its plant ({reason})")
        elif cls not in {f.cls for f in res.findings}:
            miss1.append(f"{cls}: planted change not reported ({before!r} -> {after!r})")
    return miss0, miss1


def run_canary(*, lexicons_dir: Path | None = None) -> CanaryResult:
    miss0, miss1 = canary_problems(lexicons_dir)
    return CanaryResult(
        {"0": "ABSTAIN" if miss0 else "ok", "1": "ABSTAIN" if miss1 else "ok"},
        miss0 + miss1,
        len(LAYER0_PLANTS) + 1 + len(LAYER1_PLANTS),
    )
