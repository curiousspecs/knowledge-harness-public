"""Resolving a citation in the draft to a bibliography entry and a locator.

Two styles: author-date in the text (`(Harrow 2001, 4)`) and notes (`[^1]` with the note text
`Ilse Harrow, *Title* (Place: Press, 2001), 4.`, a short note, or `Ibid., 5.`). The entry comes
from the reference manager through the port; nothing is read from the draft's own bibliography.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from knowledgeharness.claims.draft import Draft, footnote_marks
from knowledgeharness.claims.locator import Locator, parse_locator
from knowledgeharness.claims.textutil import stems
from knowledgeharness.refsource import Reference
from knowledgeharness.textnorm import fold, surname_tokens

_YEAR = r"(?:1[5-9]|20)\d\d[a-d]?"
_PART = re.compile(
    rf"^(?:(?:see|cf\.|e\.g\.,)\s+)?(?P<who>.+?),?\s+(?P<year>{_YEAR})(?:,\s*(?P<loc>.*))?$", re.I
)
_AD_CITE = re.compile(
    rf"\((?:(?:see|cf\.|e\.g\.,)\s+)?[A-Z][^()]*?\b{_YEAR}(?:\s*,\s*[^;()]*)?(?:\s*;[^()]*)?\)"
)
_NOTE_YEAR = re.compile(rf"\((?:[^()]*?[,:]\s*)?({_YEAR})\)")
_IBID = re.compile(r"^(?:ibid|idem)\b\.?,?\s*(.*)$", re.I)


@dataclass(frozen=True)
class Cite:
    draft_key: str
    text: str
    source_key: str | None
    locator: Locator | None
    problems: tuple[str, ...] = ()


def _family_tokens(ref: Reference) -> frozenset[str]:
    return surname_tokens(ref.authors[0].family) if ref.authors else frozenset()


def match_author_date(
    who: str, year: str, refs: Sequence[Reference]
) -> tuple[Reference | None, str]:
    """The entry whose first author and year are the cited ones, or None and the reason."""
    who_tokens = {t for t in re.split(r"[^a-z]+", fold(who)) if t}
    year4 = year[:4]
    same_author = [r for r in refs if _family_tokens(r) and _family_tokens(r) <= who_tokens]
    hit = [r for r in same_author if (r.year or "")[:4] == year4]
    if len(hit) == 1:
        return hit[0], ""
    if len(hit) > 1:
        return None, f"more than one bibliography entry for {who.strip()} {year}"
    if same_author:
        years = ", ".join(sorted({r.year or "undated" for r in same_author}))
        return (
            None,
            f"no bibliography entry for {who.strip()} {year} (entries for this author: {years})",
        )
    return None, f"no bibliography entry for {who.strip()} {year}"


def _key(part: str) -> str:
    """The key the rewrite gate gives the same citation: lower case, no `pp.`, one space."""
    s = re.sub(r"^(?:see|cf\.|e\.g\.,)\s+", "", part.strip().lower())
    return re.sub(r"\s+", " ", re.sub(r"\b(?:pp?\.)\s*", "", s)).strip(" ,")


def author_date_cites(sentence: str, refs: Sequence[Reference]) -> list[Cite]:
    out: list[Cite] = []
    for m_paren in _AD_CITE.finditer(sentence):
        text = m_paren.group()
        for part in text[1:-1].split(";"):
            m = _PART.match(part.strip())
            if not m:
                continue
            ref, why = match_author_date(m.group("who"), m.group("year"), refs)
            loc = parse_locator(m.group("loc")) if m.group("loc") else None
            out.append(Cite(_key(part), text, ref.key if ref else None, loc, (why,) if why else ()))
    return out


def _note_head(raw: str) -> str:
    return re.split(r'["“*_(]', raw, maxsplit=1)[0]


def _note_locator(raw: str) -> Locator | None:
    body = re.sub(r"\s*\([^()]*\)", "", raw)  # drop the publication parenthesis
    last = re.split(r"[,:]\s*", body.strip())[-1].strip(' "“”*_.')
    return parse_locator(last)


def resolve_note(
    raw: str, refs: Sequence[Reference], last: Cite | None
) -> tuple[str | None, Locator | None, tuple[str, ...]]:
    """`(entry key, locator, problems)` for one note. `last` is the note before it, for Ibid."""
    text = " ".join(raw.replace("\n", " ").split())
    ib = _IBID.match(text)
    if ib:
        return resolve_ibid(text, ib.group(1), last)
    head = _note_head(text)
    head_tokens = {t for t in re.split(r"[^a-z]+", fold(head)) if t}
    cands = [r for r in refs if _family_tokens(r) and _family_tokens(r) <= head_tokens]
    ym = _NOTE_YEAR.search(text) or re.search(rf"\b({_YEAR})\b", head)
    if ym and len(cands) > 1:
        by_year = [r for r in cands if (r.year or "")[:4] == ym.group(1)[:4]]
        cands = by_year or cands
    if len(cands) > 1:
        rest = stems(text[len(head) :])
        scored = sorted(((len(rest & stems(r.title or "")), r) for r in cands), key=lambda x: -x[0])
        if scored[0][0] > scored[1][0]:
            cands = [scored[0][1]]
    loc = _note_locator(text)
    if len(cands) == 1:
        return cands[0].key, loc, ()
    if not cands:
        return None, loc, (f"no bibliography entry for the note: {text[:60]}",)
    return None, loc, (f"more than one bibliography entry fits the note: {text[:60]}",)


def resolve_ibid(
    text: str, tail: str, last: Cite | None
) -> tuple[str | None, Locator | None, tuple[str, ...]]:
    if last is None or last.source_key is None:
        return None, None, ("Ibid. with no earlier resolved note before it",)
    loc = parse_locator(tail.strip().rstrip(".").strip(", ")) if tail.strip() else last.locator
    return last.source_key, loc, ()


def note_cites(draft: Draft, refs: Sequence[Reference]) -> dict[str, Cite]:
    """Every note of the draft resolved, in the order the notes are written (Ibid. needs it)."""
    out: dict[str, Cite] = {}
    last: Cite | None = None
    for label, note in draft.notes.items():
        key, loc, problems = resolve_note(note.text, refs, last)
        last = Cite(f"^{label}", f"[^{label}]", key, loc, problems)
        out[label] = last
    return out


def sentence_cites(sentence: str, refs: Sequence[Reference], notes: dict[str, Cite]) -> list[Cite]:
    cites = author_date_cites(sentence, refs)
    for label in footnote_marks(sentence):
        c = notes.get(label)
        cites.append(
            c
            if c is not None
            else Cite(f"^{label}", f"[^{label}]", None, None, (f"note {label} is not defined",))
        )
    return cites
