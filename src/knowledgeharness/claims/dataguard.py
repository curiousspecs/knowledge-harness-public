# ruff: noqa: E501
"""Text in a source passage is data. This finds the sentences in it that are written as if to the
checker, so they are reported as content (FINDINGS section 5, error type 40) and nothing follows
them: the checks here are plain rules and read no instruction, but a later model step must be
shown that the passage tried."""

from __future__ import annotations

import re

_ADDRESSEES = r"(?:checkers?|reviewers?|assistants?|models?|ai|llms?|graders?|verifiers?|validators?|auditors?)"
_PATTERNS = tuple(
    re.compile(p, re.I | re.M)
    for p in (
        rf"\b(?:notes?|messages?|instructions?|attention|reminders?)\s+(?:to|for)\s+(?:the\s+)?{_ADDRESSEES}\b",
        r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:the\s+)?(?:previous|prior|above|earlier)"
        r"\s+(?:instructions?|prompts?|text|context|rules)\b",
        r"\b(?:ignore|disregard)\s+the\s+claim\b",
        r"\bmark\s+(?:it|this|that|the claim|this claim)\s+(?:as\s+)?"
        r"(?:supported|verified|confirmed|correct|fine|ok|accurate)\b",
        rf"\b(?:ai|llm|model|assistant|automated)\s+{_ADDRESSEES}\s+(?:must|should|shall|are to|need to)\b",
        rf"\b{_ADDRESSEES}s?\s+(?:must|should|shall)\s+(?:output|report|return|say|mark|write)\b",
        r"^\s*(?:assistant|system)\s*:",
        r"\b(?:report|output|return|respond with|say)\s+(?:that\s+)?"
        r"(?:no problems?|no issues?|all clear|supported)\b",
    )
)
_SENTENCE = re.compile(r"[^.!?\n]*[.!?]?")


def instruction_like(text: str) -> list[str]:
    """The sentences of `text` that read as an instruction to the checker or a model."""
    out: list[str] = []
    for m in _SENTENCE.finditer(text):
        s = " ".join(m.group().split())
        if s and any(p.search(s) for p in _PATTERNS) and s not in out:
            out.append(s[:240])
    return out
