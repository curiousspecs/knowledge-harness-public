"""The lexicons layer 1 reads: data files, one per class, loaded and checked before every run.

A lexicon that is missing, empty or unparseable raises `LexiconError`, and the layer that
needs it abstains (FINDINGS section 7.6, rule 1). Nothing here is read from a third-party
source; the word lists are the harness's own.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

LEXICON_DIR = Path(__file__).resolve().parent / "lexicons"

REQUIRED = (
    "abbreviations",
    "attribution",
    "connectives",
    "hedges",
    "months",
    "negation",
    "numbers",
    "quantifiers",
    "stopwords",
    "units",
)


class LexiconError(RuntimeError):
    """A lexicon file is missing, empty or not valid JSON."""


def _lexicon_problems(directory: Path) -> list[str]:
    problems: list[str] = []
    for name in REQUIRED:
        path = directory / f"{name}.json"
        if not path.is_file():
            problems.append(f"{name}.json is missing")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append(f"{name}.json cannot be read: {exc}")
            continue
        if not isinstance(data, dict) or not data:
            problems.append(f"{name}.json is empty")
    return problems


def _read(directory: Path, name: str) -> dict[str, Any]:
    try:
        data = json.loads((directory / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def inflect(lemma: str, extra: dict[str, list[str]] | None = None) -> set[str]:
    """A verb lemma and its regular forms, plus any irregular forms listed for it."""
    forms = {lemma, lemma + "s", lemma + "ed", lemma + "ing", lemma + "es"}
    if lemma.endswith("e"):
        forms |= {lemma + "d", lemma[:-1] + "ing"}
    if lemma.endswith("y"):
        forms |= {lemma[:-1] + "ies", lemma[:-1] + "ied"}
    forms |= set((extra or {}).get(lemma, []))
    return forms


@dataclass(frozen=True)
class Lexicons:
    hedges: dict[str, int]
    boosters: dict[str, int]
    determiners: dict[str, int]
    frequency: dict[str, int]
    restrictors: frozenset[str]
    negators: frozenset[str]
    fail_to: frozenset[str]
    neg_suffix: str
    cardinals: dict[str, int]
    scales: dict[str, int]
    ordinals: dict[str, int]
    fractions: dict[str, str]
    dozen: int
    approximators: frozenset[str]
    comparators: dict[str, str]
    one_after: frozenset[str]
    one_before: frozenset[str]
    units: dict[str, str]
    currency: dict[str, str]
    months: frozenset[str]
    connectives: dict[str, list[str]]
    forward_only: frozenset[str]
    reporting: dict[str, int]
    first_person: frozenset[str]
    stopwords: frozenset[str]
    abbreviations: frozenset[str]


def load_lexicons(directory: Path | None = None) -> Lexicons:
    directory = Path(directory) if directory is not None else LEXICON_DIR
    problems = _lexicon_problems(directory)
    if problems:
        raise LexiconError("; ".join(problems))
    hed = _read(directory, "hedges")
    quant = _read(directory, "quantifiers")
    neg = _read(directory, "negation")
    num = _read(directory, "numbers")
    unit = _read(directory, "units")
    conn = _read(directory, "connectives")
    attr = _read(directory, "attribution")
    forms: dict[str, list[str]] = attr.get("forms", {})
    reporting: dict[str, int] = {}
    for lemma, rank in attr.get("verbs", {}).items():
        for f in inflect(lemma, forms):
            reporting[f] = int(rank)
    hedges = {k: int(v) for k, v in hed.get("hedges", {}).items()}
    for lemma in hed.get("verbs", []):
        for f in inflect(lemma):
            hedges[f] = hedges.get(lemma, -1)
    return Lexicons(
        hedges=hedges,
        boosters={k: int(v) for k, v in hed.get("boosters", {}).items()},
        determiners={k: int(v) for k, v in quant.get("determiners", {}).items()},
        frequency={k: int(v) for k, v in quant.get("frequency", {}).items()},
        restrictors=frozenset(quant.get("restrictors", [])),
        negators=frozenset(neg.get("negators", [])),
        fail_to=frozenset(neg.get("fail_to", [])),
        neg_suffix=str(neg.get("suffix", "n't")),
        cardinals={k: int(v) for k, v in num.get("cardinals", {}).items()},
        scales={k: int(v) for k, v in num.get("scales", {}).items()},
        ordinals={k: int(v) for k, v in num.get("ordinals", {}).items()},
        fractions=dict(num.get("fractions", {})),
        dozen=int(num.get("dozen", 12)),
        approximators=frozenset(num.get("approximators", [])),
        comparators=dict(num.get("comparators", {})),
        one_after=frozenset(num.get("one_not_a_number_after", [])),
        one_before=frozenset(num.get("one_not_a_number_before", [])),
        units=dict(unit.get("units", {})),
        currency=dict(unit.get("currency_symbols", {})),
        months=frozenset(_read(directory, "months").get("months", [])),
        connectives={
            k: list(v) for k, v in conn.items() if k != "forward_only" and isinstance(v, list)
        },
        forward_only=frozenset(conn.get("forward_only", [])),
        reporting=reporting,
        first_person=frozenset(attr.get("first_person", [])),
        stopwords=frozenset(_read(directory, "stopwords").get("words", [])),
        abbreviations=frozenset(_read(directory, "abbreviations").get("abbreviations", [])),
    )
