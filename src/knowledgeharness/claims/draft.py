# ruff: noqa: E501
"""The draft as the claim ledger reads it: body sentences, footnote definitions, back matter.

Claims are read from the body only. A heading named References, Bibliography, Works Cited, Notes,
Endnotes, Footnotes or Sources starts the back matter; footnote definitions (`[^1]: ...`) are
notes, not prose. Sentences keep their footnote marks. An author's `[n]` marker at the start of
a sentence is parsed off and kept apart: it declares that the sentence is a claim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from knowledgeharness.claims.textutil import lexicons
from knowledgeharness.rewrite.spans import find_spans

_BACK = re.compile(
    r"^#{1,6}[ \t]*(?:references|bibliography|works cited|notes|endnotes|footnotes|sources)"
    r"[ \t]*#*[ \t]*$",
    re.I | re.M,
)
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*#*[ \t]*$", re.M)
_FN_DEF = re.compile(r"^\[\^([^\]\s]+)\]:[ \t]*(.*(?:\n(?:    |\t)[^\n]*)*)", re.M)
_MARKER = re.compile(r"^\[(\d+)\][ \t]+")
_PARA = re.compile(r"(?:[^\n]|\n(?![ \t]*\n))+")
_END = re.compile("([.!?])([\"”’')\\]\x01]*)(\\s+)")
_FN_MARK = re.compile(r"\[\^[^\]\s]+\]")
_BLOCK_TYPES = ("front_matter", "table", "math", "code")
_INNER, _MARK = "\x02", "\x01"


@dataclass(frozen=True)
class Sent:
    text: str
    start: int
    end: int
    section: str | None
    marker: int | None


@dataclass(frozen=True)
class Note:
    label: str
    text: str
    start: int
    end: int


@dataclass(frozen=True)
class Draft:
    text: str
    sentences: tuple[Sent, ...]
    notes: dict[str, Note]
    body_end: int


def _blank(chars: list[str], a: int, b: int, ch: str = " ") -> None:
    for i in range(a, b):
        if chars[i] != "\n":
            chars[i] = ch


def _masked_body(text: str, body_end: int) -> tuple[list[str], list[str]]:
    """Two copies of the body: `plain` with blocks, headings and footnote definitions blanked, and
    `split` where also quotations, citations and footnote marks are masked for sentence splitting."""
    plain = list(text[:body_end])
    for sp in find_spans(text[:body_end]):
        is_block = sp.type in _BLOCK_TYPES or (sp.type == "quotation" and sp.text.startswith(">"))
        is_block = is_block or (sp.type == "link" and bool(re.match(r"\s*\[[^\]]+\]:", sp.text)))
        is_block = is_block or (
            sp.type == "citation" and sp.text.startswith("[^") and ":" in sp.text[:12]
        )
        if is_block:
            _blank(plain, sp.start, sp.end)
    for m in _FN_DEF.finditer(text[:body_end]):
        _blank(plain, m.start(), m.end())
    for m in _HEADING.finditer(text[:body_end]):
        _blank(plain, m.start(), m.end())
    split = list(plain)
    for sp in find_spans("".join(plain)):
        if sp.type == "quotation":
            keep = 2 if re.search(r"[.!?][\"”’']$", sp.text) else 0
            _blank(split, sp.start, sp.end - keep, _INNER)
        elif sp.type == "citation":
            _blank(split, sp.start, sp.end, _MARK)
        elif sp.type in ("code", "link"):
            _blank(split, sp.start, sp.end, _INNER)
    return plain, split


def _sections(text: str, body_end: int) -> list[tuple[int, str]]:
    return [(m.start(), m.group(2)) for m in _HEADING.finditer(text[:body_end])]


def parse_draft(text: str) -> Draft:
    back = _BACK.search(text)
    notes = {
        m.group(1): Note(m.group(1), " ".join(m.group(2).split()), m.start(), m.end())
        for m in _FN_DEF.finditer(text)
    }
    body_end = back.start() if back else len(text)
    plain, split = _masked_body(text, body_end)
    sections = _sections(text, body_end)
    abbr = lexicons().abbreviations
    out: list[Sent] = []
    pt, st = "".join(plain), "".join(split)
    for para in _PARA.finditer(pt):
        a, b = para.span()
        if not pt[a:b].strip():
            continue
        start = 0
        seg = st[a:b]
        for m in _END.finditer(seg):
            if m.group(1) == ".":
                word = re.search(r"([A-Za-z.]+)$", seg[: m.start()])
                w = word.group(1).lower().rstrip(".") if word else ""
                if w in abbr or (len(w) == 1 and w.isalpha()):
                    continue
            nxt = seg[m.end() : m.end() + 1]
            if not nxt or not (nxt.isupper() or nxt.isdigit() or nxt in '"“‘([<' + _INNER):
                continue
            _emit(text, pt, a + start, a + m.end(2), sections, out)
            start = m.end()
        _emit(text, pt, a + start, b, sections, out)
    return Draft(text, tuple(out), notes, body_end)


def _emit(
    text: str, plain: str, s: int, e: int, sections: list[tuple[int, str]], out: list[Sent]
) -> None:
    raw = plain[s:e]
    lead = len(raw) - len(raw.lstrip())
    s += lead
    raw = raw.strip()
    if not any(c.isalnum() for c in raw):
        return
    e = s + len(raw)
    marker = None
    m = _MARKER.match(text[s:e])
    if m:
        marker = int(m.group(1))
        s += m.end()
    section = None
    for pos, name in sections:
        if pos < s:
            section = name
    out.append(Sent(text[s:e], s, e, section, marker))


def footnote_marks(sentence: str) -> list[str]:
    """The labels of the footnote marks in a sentence, in order."""
    return [m.group()[2:-1] for m in _FN_MARK.finditer(sentence)]
