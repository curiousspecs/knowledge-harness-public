"""Layer 0: protected spans (FINDINGS section 7.2, KH-10).

Code, front matter, link targets, quotations and citations are swapped for placeholders before
a rewriter sees the text, and put back afterwards. Tables and maths are found and reported and
swapped the same way, so they are left alone. `span_problems` compares the final bytes with the
original's, whatever pipeline produced them.

Not found (stated limits): indented code blocks, HTML, a quotation that crosses a blank line,
numeric citations such as `[12]` (which collide with claim markers), nested parentheses.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.rewrite.lexicon import load_lexicons

PROTECTED_TYPES = ("front_matter", "code", "link", "quotation", "citation")
REPORTED_TYPES = ("table", "math")
FROZEN = "frozen"

PLACEHOLDER_RE = re.compile(r"<<KH-P\d{4}>>")


@dataclass(frozen=True)
class Span:
    type: str
    start: int
    end: int
    text: str
    placeholder: str = ""


@dataclass(frozen=True)
class SpanProblem:
    type: str
    reason: str
    text: str
    placeholder: str = ""


_AUTHOR = r"[A-Z][^\W\d_]+(?:[-'’][^\W\d_]+)*"
_NAME = rf"{_AUTHOR}(?:\s+(?:and|&|de|van|von|der|du|la|di)\s+{_AUTHOR}|\s+{_AUTHOR}|\s+et al\.?)*"
_YEAR = r"(?:1[5-9]|20)\d\d[a-d]?"
_WORK = rf"{_NAME},?\s+{_YEAR}(?:,\s*[^;()]*)?"
_PAREN_CITE = re.compile(rf"\((?:(?:see|cf\.|e\.g\.,)\s+)?{_WORK}(?:;\s*{_WORK})*\)")
_NARRATIVE_CITE = re.compile(rf"\b{_AUTHOR}(?: et al\.)?\s(?P<x>\({_YEAR}(?:,\s*[^()]*)?\))")
_PANDOC = re.compile(r"\[[^\]\n]*?@[A-Za-z_][^\]\n]*\]|(?<![\w@])@[A-Za-z_][\w:.\-]*\w")
_LATEX = re.compile(
    r"\\(?:cite|citep|citet|parencite|textcite|autocite|footcite)\*?(?:\[[^\]]*\])*\{[^}]*\}"
)
_FOOTNOTE_MARK = re.compile(r"\[\^[^\]\s]+\]")
_FOOTNOTE_DEF = re.compile(r"^\[\^[^\]\n]+\]:[^\n]*(?:\n(?:    |\t)[^\n]*)*", re.M)
_LINK_DEF = re.compile(r"^ {0,3}\[(?!\^)[^\]\n]+\]:[ \t]*\S[^\n]*", re.M)
_INLINE_LINK = re.compile(r'!?\[(?:[^\[\]\n]|\\.)*\]\([^)\s]*(?:\s+"[^"\n]*")?\)')
_REF_LINK = re.compile(r"!?\[[^\]\n]+\]\[[^\]\n]*\]")
_AUTOLINK = re.compile(r"<(?:https?|ftp|mailto):[^>\s]+>")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_DISPLAY_MATH = re.compile(r"\$\$.*?\$\$", re.S)
_INLINE_MATH = re.compile(r"(?<![\\$])\$(?=[^\s$])[^$\n]*?(?<=\S)\$(?![\d$])")
_CURLY = re.compile(r"“(?:(?!\n[ \t]*\n)[^“”])+”")
_ALIGN_ROW = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
_FRONT = re.compile(r"\A---[ \t]*\n.*?\n---[ \t]*(?=\n|\Z)", re.S)
_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})[^\n]*$")


def _eol(text: str, end: int) -> int:
    """`end` moved past one line terminator (LF or CRLF) if one follows (a block owns it)."""
    if text.startswith("\r\n", end):
        return end + 2
    return end + 1 if text.startswith("\n", end) else end


def _lines(text: str) -> list[tuple[int, int, str]]:
    out, pos = [], 0
    for line in text.split("\n"):
        out.append((pos, pos + len(line), line))
        pos += len(line) + 1
    return out


def _fenced(text: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    lines = _lines(text)
    i = 0
    while i < len(lines):
        m = _FENCE.match(lines[i][2].rstrip("\r"))
        if not m:
            i += 1
            continue
        mark = m.group(2)
        j = i + 1
        while j < len(lines):
            ln = lines[j][2].strip()
            if ln.startswith(mark[0] * len(mark)) and set(ln) == {mark[0]}:
                break
            j += 1
        last = min(j, len(lines) - 1)
        out.append((lines[i][0], _eol(text, lines[last][1]), "code"))
        i = last + 1
    return out


def _tables(text: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    lines = _lines(text)
    i = 0
    while i + 1 < len(lines):
        head, sep = lines[i][2], lines[i + 1][2]
        if "|" in head and "|" in sep and _ALIGN_ROW.match(sep) and "-" in sep:
            j = i + 1
            while j + 1 < len(lines) and "|" in lines[j + 1][2] and lines[j + 1][2].strip():
                j += 1
            out.append((lines[i][0], _eol(text, lines[j][1]), "table"))
            i = j + 1
        else:
            i += 1
    return out


def _blockquotes(text: str) -> list[tuple[int, int, str]]:
    out: list[tuple[int, int, str]] = []
    lines = _lines(text)
    i = 0
    while i < len(lines):
        if lines[i][2].lstrip().startswith(">"):
            j = i
            while j + 1 < len(lines) and lines[j + 1][2].lstrip().startswith(">"):
                j += 1
            out.append((lines[i][0], _eol(text, lines[j][1]), "quotation"))
            i = j + 1
        else:
            i += 1
    return out


def _resolve(cands: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    kept: list[tuple[int, int, str]] = []
    for c in sorted(cands, key=lambda c: (c[0], -(c[1] - c[0]))):
        if kept and c[0] < kept[-1][1]:
            continue
        kept.append(c)
    return kept


def _regex(text: str, rx: re.Pattern[str], typ: str) -> list[tuple[int, int, str]]:
    group = "x" if "x" in rx.groupindex else 0
    return [(m.start(group), m.end(group), typ) for m in rx.finditer(text)]


def _straight_quotes(text: str, kept: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    inside = [(s, e) for s, e, t in kept if t != "quotation"]
    out: list[tuple[int, int, str]] = []
    for para in re.finditer(r"(?:[^\n]|\n(?![ \t]*\n))+", text):
        pos = [
            m.start()
            for m in re.finditer('"', para.group())
            if not any(s <= para.start() + m.start() < e for s, e in inside)
            and not (m.start() > 0 and para.group()[m.start() - 1].isdigit())
        ]
        for a, b in zip(pos[0::2], pos[1::2], strict=False):
            out.append((para.start() + a, para.start() + b + 1, "quotation"))
    return out


def _frozen(text: str, kept: list[tuple[int, int, str]]) -> list[tuple[int, int, str]]:
    lex = load_lexicons()
    words = (
        set(lex.hedges)
        | set(lex.boosters)
        | set(lex.determiners)
        | set(lex.frequency)
        | set(lex.restrictors)
    )
    out = []
    for m in re.finditer(r"[A-Za-z]+", text):
        if m.group().lower() not in words:
            continue
        if m.group() == "May" and re.match(r"\s+\d", text[m.end() : m.end() + 4]):
            continue
        if any(s <= m.start() < e for s, e, _ in kept):
            continue
        out.append((m.start(), m.end(), FROZEN))
    return out


def find_spans(text: str, *, freeze: bool = False) -> list[Span]:
    """Every protected or reported span, non-overlapping, in order. With `freeze`, hedge,
    booster and quantifier words are spans too (decision D20)."""
    cands: list[tuple[int, int, str]] = []
    front = _FRONT.match(text)
    if front:
        cands.append((front.start(), _eol(text, front.end()), "front_matter"))
    cands += _fenced(text) + _tables(text) + _blockquotes(text)
    cands += [(s, _eol(text, e), t) for s, e, t in _regex(text, _DISPLAY_MATH, "math")]
    cands += [(s, _eol(text, e), t) for s, e, t in _regex(text, _FOOTNOTE_DEF, "citation")]
    cands += [(s, _eol(text, e), t) for s, e, t in _regex(text, _LINK_DEF, "link")]
    cands += _regex(text, _INLINE_CODE, "code")
    for rx in (_INLINE_LINK, _REF_LINK, _AUTOLINK):
        cands += _regex(text, rx, "link")
    cands += _regex(text, _INLINE_MATH, "math") + _regex(text, _CURLY, "quotation")
    for rx in (_PAREN_CITE, _NARRATIVE_CITE, _PANDOC, _LATEX, _FOOTNOTE_MARK):
        cands += _regex(text, rx, "citation")
    kept = _resolve(cands)
    kept = _resolve(kept + _straight_quotes(text, kept))
    if freeze:
        kept = _resolve(kept + _frozen(text, kept))
    return [Span(t, s, e, text[s:e]) for s, e, t in kept]


def _placeholder_problems(by_ph: dict[str, Span], counts: Counter[str]) -> list[SpanProblem]:
    problems: list[SpanProblem] = []
    for ph, s in by_ph.items():
        n = counts.get(ph, 0)
        if n != 1:
            problems.append(SpanProblem(s.type, "missing" if n == 0 else "duplicated", s.text, ph))
    for ph in counts:
        if ph not in by_ph:
            problems.append(SpanProblem("placeholder", "unknown", ph, ph))
    return problems


@dataclass(frozen=True)
class Restored:
    text: str
    problems: list[SpanProblem] = field(default_factory=list)


@dataclass(frozen=True)
class Protected:
    original: str
    masked: str
    spans: list[Span]

    def restore(self, rewritten: str) -> Restored:
        """Put the original bytes back; a missing or duplicated placeholder is reported."""
        by_ph = {s.placeholder: s for s in self.spans}
        problems = _placeholder_problems(by_ph, Counter(PLACEHOLDER_RE.findall(rewritten)))
        text = PLACEHOLDER_RE.sub(
            lambda m: by_ph[m.group()].text if m.group() in by_ph else "", rewritten
        )
        return Restored(text, problems)


def protect(text: str, *, freeze: bool = False) -> Protected:
    if PLACEHOLDER_RE.search(text):
        raise ValueError("the text already contains a placeholder-shaped string")
    spans = find_spans(text, freeze=freeze)
    out: list[str] = []
    placed: list[Span] = []
    pos = 0
    for i, s in enumerate(spans, 1):
        ph = f"<<KH-P{i:04d}>>"
        out.append(text[pos : s.start])
        out.append(ph)
        placed.append(Span(s.type, s.start, s.end, s.text, ph))
        pos = s.end
    out.append(text[pos:])
    return Protected(text, "".join(out), placed)


def span_problems(before: str, after: str, *, freeze: bool = False) -> list[SpanProblem]:
    """Each protected span of `before` must occur, byte for byte, in `after` as often as it did."""
    need = Counter(s.text for s in find_spans(before, freeze=freeze))
    kinds = {s.text: s.type for s in find_spans(before, freeze=freeze)}
    out = []
    for text, n in need.items():
        if after.count(text) < n:
            out.append(SpanProblem(kinds[text], "altered or missing", text))
    return out


def span_file_problems(before: Path, after: Path) -> list[SpanProblem]:
    return span_problems(
        before.read_bytes().decode("utf-8", "surrogateescape"),
        after.read_bytes().decode("utf-8", "surrogateescape"),
    )
