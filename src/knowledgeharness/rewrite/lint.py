"""AI-tell lint (KH-10): detect only. It reports phrases in prose and changes nothing.

A phrase inside a protected or reported span (front matter, code, a quotation, a link, a
citation, a table, maths) is never reported. Rewriting is a separate act, through the gate.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from knowledgeharness.rewrite.lexicon import LEXICON_DIR, LexiconError
from knowledgeharness.rewrite.spans import find_spans


@dataclass(frozen=True)
class LintFinding:
    phrase: str
    start: int
    end: int


def _phrases() -> list[str]:
    try:
        data = json.loads((LEXICON_DIR / "style_phrases.json").read_text(encoding="utf-8"))
        return [str(p) for p in data["phrases"]]
    except (OSError, ValueError, KeyError) as exc:
        raise LexiconError(f"style_phrases.json: {exc}") from exc


def lint(text: str) -> list[LintFinding]:
    spans = [(s.start, s.end) for s in find_spans(text)]
    found: list[LintFinding] = []
    for phrase in _phrases():
        for m in re.finditer(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.I):
            if any(s <= m.start() < e for s, e in spans):
                continue
            found.append(LintFinding(m.group(), m.start(), m.end()))
    found.sort(key=lambda f: (f.start, -(f.end - f.start)))
    kept: list[LintFinding] = []
    for f in found:
        if not kept or f.start >= kept[-1].end:
            kept.append(f)
    return kept
