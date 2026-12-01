"""Sentences and word signatures for alignment. Plain rules, no model."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise

from knowledgeharness.rewrite.spans import find_spans

_MASK = ""
_BLOCK_START = re.compile(r"\n(?=(?:#{1,6} |[-*+] |\d+[.)] |\[\^))")
_PARA = re.compile(r"(?:[^\n]|\n(?![ \t]*\n))+")
_END = re.compile(r"([.!?])([\"”’')\]]*)(\s+)")
_WORD = re.compile(r"[A-Za-z][A-Za-z’'\-]*|\d+(?:[.,]\d+)*")


@dataclass(frozen=True)
class Sentence:
    text: str
    start: int
    end: int


def _is_block(span_type: str, text: str) -> bool:
    if span_type in ("front_matter", "table") or ("\n" in text and span_type in ("math", "code")):
        return True
    if span_type == "code" and text.startswith(("```", "~~~")):
        return True
    if span_type == "quotation" and text.startswith(">"):
        return True
    return span_type == "link" and bool(re.match(r"\s*\[[^\]]+\]:", text))


def prose_sentences(raw: str, abbreviations: frozenset[str]) -> tuple[list[Sentence], int]:
    """The prose sentences of `raw`, and the count of characters that are not prose
    (front matter, fenced code, tables, display maths, block quotes, link definitions)."""
    spans = find_spans(raw)
    chars = list(raw)
    non_prose = 0
    for s in spans:
        if _is_block(s.type, s.text):
            non_prose += s.end - s.start
            for i in range(s.start, s.end):
                chars[i] = "\n"  # a block is a hard boundary; offsets stay the same
        else:
            keep = ""
            if s.type == "quotation":
                m = re.search(r"[.!?][\"”’']$", s.text)
                keep = m.group() if m else ""
            for i in range(s.start, s.end - len(keep)):
                chars[i] = _MASK
    masked = "".join(chars)
    out: list[Sentence] = []
    for para in _PARA.finditer(masked):
        base = para.start()
        text = para.group()
        cuts = [0] + [m.end() for m in _BLOCK_START.finditer(text)]
        cuts.append(len(text))
        for a, b in pairwise(cuts):
            _split(masked, base + a, base + b, abbreviations, out, raw)
    return out, non_prose


def _split(
    masked: str, a: int, b: int, abbr: frozenset[str], out: list[Sentence], raw: str
) -> None:
    seg = masked[a:b]
    start = 0
    for m in _END.finditer(seg):
        if m.group(1) == ".":
            word = re.search(r"([A-Za-z.]+)$", seg[: m.start()])
            w = word.group(1).lower().rstrip(".") if word else ""
            if w in abbr or (len(w) == 1 and w.isalpha()):
                continue
        nxt = seg[m.end() : m.end() + 1]
        if not nxt or not (nxt.isupper() or nxt.isdigit() or nxt in '"“‘([<' + _MASK):
            continue
        _emit(raw, a + start, a + m.end(2), out)
        start = m.end()
    _emit(raw, a + start, b, out)


def _emit(raw: str, s: int, e: int, out: list[Sentence]) -> None:
    text = raw[s:e]
    lead = len(text) - len(text.lstrip())
    text = text.strip()
    if text and any(c.isalnum() for c in text):
        out.append(Sentence(text, s + lead, s + lead + len(text)))


def words(text: str) -> list[str]:
    return [w.lower().replace("’", "'") for w in _WORD.findall(text)]


def stem(word: str) -> str:
    w = word.lower().strip("'-")
    if w.endswith("'s"):
        w = w[:-2]
    for suf, cut in (("ies", 3), ("ing", 3), ("ed", 2), ("es", 2), ("s", 1)):
        if w.endswith(suf) and len(w) - cut >= 4 and not w.endswith("ss"):
            w = w[:-cut] + ("y" if suf == "ies" else "")
            break
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def signature(text: str, stopwords: frozenset[str]) -> frozenset[str]:
    sig = {stem(w) for w in words(text) if w not in stopwords}
    return frozenset(sig or {stem(w) for w in words(text)})
