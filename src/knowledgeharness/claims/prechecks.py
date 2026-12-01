"""CL stage 4, the part that needs no model: numbers, names, strength words and scope words.

Findings stand whatever a judge says later (FINDINGS section 4, KH-04 step 2). Each compares the
claim sentence with the located passage; nothing is inferred. A lexicon that cannot be read means
the check abstains and says so.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from knowledgeharness.claims.textutil import number_set, numbers_in, tokens
from knowledgeharness.textnorm import fold

LEXICON = Path(__file__).resolve().parent / "lexicons" / "strength_scope.json"
_CITE = re.compile(r"\[\^[^\]\s]+\]|\([^()]*(?:1[5-9]|20)\d\d[^()]*\)")
_NAME = re.compile(r"[A-Z][^\W\d_]+(?:['’-][^\W\d_]+)*")


class LexiconMissing(RuntimeError):
    pass


@dataclass(frozen=True)
class Finding:
    code: str
    claim_span: str
    passage_span: str = ""


@cache
def _lexicon() -> dict[str, object]:
    try:
        data = json.loads(LEXICON.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise LexiconMissing(f"{LEXICON.name}: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise LexiconMissing(f"{LEXICON.name} is empty")
    return data


def _words(key: str) -> frozenset[str]:
    value = _lexicon().get(key, {})
    return frozenset(str(k) for k in value) if isinstance(value, (dict, list)) else frozenset()


def _bare(text: str) -> str:
    return _CITE.sub(" ", text)


def number_findings(claim: str, passage: str) -> list[Finding]:
    have = number_set(passage)
    out = []
    for written, norm in numbers_in(_bare(claim)):
        if norm not in have:
            out.append(Finding("NUMBER NOT IN PASSAGE", written))
    return out


def name_findings(claim: str, passage: str, known: Collection[str]) -> list[Finding]:
    have = set(tokens(passage))
    skip = {fold(k) for k in known}
    bare = _bare(claim)
    out = []
    for m in _NAME.finditer(bare):
        before = bare[: m.start()].rstrip()
        if not before or before[-1] in '.!?:"“(' or fold(m.group()) in skip:
            continue
        parts = tokens(m.group())
        if parts and not all(p in have or p in skip for p in parts):
            out.append(Finding("NAME NOT IN PASSAGE", m.group()))
    return out


def strength_findings(claim: str, passage: str) -> list[Finding]:
    strong, weak = _words("strong"), _words("weak")
    ctoks, ptoks = tokens(_bare(claim)), tokens(passage)
    hedge = next((t for t in ptoks if t in weak), None)
    if hedge is None:
        return []
    return [
        Finding("STRENGTH RAISED", t, hedge)
        for t in dict.fromkeys(ctoks)
        if t in strong and t not in ptoks
    ]


def scope_findings(claim: str, passage: str) -> list[Finding]:
    broad, narrow = _words("broad"), _words("narrow")
    ctoks, ptoks = tokens(_bare(claim)), tokens(passage)
    limited = next((t for t in ptoks if t in narrow), None)
    if limited is None:
        return []
    return [
        Finding("SCOPE WIDENED", t, limited)
        for t in dict.fromkeys(ctoks)
        if t in broad and t not in ptoks
    ]


def prechecks(claim: str, passage: str, *, known_names: Collection[str] = ()) -> list[Finding]:
    return (
        number_findings(claim, passage)
        + name_findings(claim, passage, known_names)
        + strength_findings(claim, passage)
        + scope_findings(claim, passage)
    )
