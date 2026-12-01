"""CL stage 3: find the cited passage in the sidecar text (KH-03; D24).

The page cited is a printed page. The window is the cited page and one either side. A quotation
is searched as a run of words (case, accents, punctuation and a line-end hyphen do not count);
a paraphrase is ranked by the content words, numbers and names the sentence shares with the
claim. Outcomes: QUOTE ON PAGE, QUOTE NEARBY, QUOTE ELSEWHERE, QUOTE NOT FOUND, NO MATCHING
PASSAGE ON PAGE, PAGE OUT OF RANGE, LOCATOR NOT CHECKABLE (data model section 6). The codes
are used for a paraphrase too; `method` says which search ran.

Text on an OCR page that does not match is reported as "not found on an OCR page": OCR noise is
not evidence against a citation.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from knowledgeharness.claims import dataguard
from knowledgeharness.claims.locator import Locator
from knowledgeharness.claims.sidecar import Sidecar
from knowledgeharness.claims.textutil import lexicons, number_set, stems, tokens
from knowledgeharness.rewrite.text import stem

MIN_QUOTE_WORDS = 3
FUZZY_MIN_WORDS = 4
FUZZY_RATIO = 0.8
MIN_COVERAGE = 0.5  # share of the claim's content words a passage must carry
MIN_SHARED = 3
OCR_CAUSE = (
    "not found on an OCR page: OCR text differs from the page, so this is not evidence against "
    "the citation"
)
_ELLIPSIS = re.compile(r"\[?\s*(?:\.\s?\.\s?\.|…)\s*\]?")
_FRAGMENT_SPLIT = re.compile(r"\[[^\]]*\]")
_SENTENCES = re.compile(r"(?<=[.!?])\s+|\n+")
_CITE = re.compile(r"\[\^[^\]\s]+\]|\([^()]*(?:1[5-9]|20)\d\d[^()]*\)")


@dataclass(frozen=True)
class PassageResult:
    outcome: str
    method: str = "none"  # quotation, paraphrase, none
    cause: str = ""
    layout: str | None = None
    sidecar_path: str | None = None
    cited_page: str | None = None
    found_page: str | None = None
    found_index: int | None = None
    page_map: str | None = None
    ocr: bool = False
    passage_text: str = ""
    window_text: str = ""
    differs: bool = False
    quote_diff: list[dict[str, str]] = field(default_factory=list)
    instruction_like: list[str] = field(default_factory=list)


def not_checkable(cause: str, **kw: Any) -> PassageResult:
    return PassageResult("LOCATOR NOT CHECKABLE", cause=cause, **kw)


# --- pages -----------------------------------------------------------------------------------


def page_in_range(sc: Sidecar, loc: Locator) -> tuple[list[int] | None, str]:
    """PDF page indexes the locator names, or None and why it is out of range."""
    pages = loc.pages()
    assert pages is not None
    first, last = (sc.index_of(pages[0]), sc.index_of(pages[1]))
    if first is None or last is None or last < first:
        missing = pages[0] if first is None else pages[1]
        return None, (
            f"page {missing} is not in the source (printed pages {sc.labels[0]} to {sc.labels[-1]})"
        )
    return list(range(first, last + 1)), ""


def _window(sc: Sidecar, cited: list[int]) -> list[int]:
    lo, hi = max(1, min(cited) - 1), min(sc.page_count, max(cited) + 1)
    return list(range(lo, hi + 1))


def _window_text(sc: Sidecar, indexes: Sequence[int]) -> str:
    return "\n".join(sc.pages[i - 1] for i in indexes)


def _band(index: int, cited: list[int]) -> int:
    """0 on the cited page(s), 1 one page off, 2 further."""
    gap = min(abs(index - c) for c in cited)
    return 0 if index in cited else (1 if gap == 1 else 2)


# --- quotations ------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Hit:
    start: int
    end: int
    pages: tuple[int, ...]
    exact: bool
    diff: tuple[tuple[str, str], ...] = ()


def find_quote(sc: Sidecar, q: list[str]) -> list[_Hit]:
    """Every place the run of words `q` occurs: exactly, or (four words or more) within one word
    in five. The text of every page is one stream, so a quotation may cross a page break."""
    flat = sc.page_tokens()
    words = [w for w, _p in flat]
    n = len(q)
    hits = [
        _Hit(i, i + n, tuple(sorted({p for _w, p in flat[i : i + n]})), True)
        for i in range(len(words) - n + 1)
        if words[i : i + n] == q
    ]
    if hits or n < FUZZY_MIN_WORDS:
        return hits
    qset = set(q)
    best: tuple[int, int, int, list[str]] | None = None  # edits, start, end, window
    for size in (n, n - 1, n + 1):
        for i in range(max(0, len(words) - size + 1)):
            window = words[i : i + size]
            if sum(1 for w in window if w in qset) < 0.6 * n:
                continue
            if difflib.SequenceMatcher(None, q, window, autojunk=False).ratio() < FUZZY_RATIO:
                continue
            edits = sum(max(len(a), len(b)) for a, b in quote_difference(q, window))
            if best is None or edits < best[0]:
                best = (edits, i, i + size, window)
    if best is None:
        return []
    _e, i, j, window = best
    diff = quote_difference(q, window)
    return [_Hit(i, j, tuple(sorted({p for _w, p in flat[i:j]})), False, diff)]


def quote_difference(q: list[str], found: list[str]) -> tuple[tuple[str, str], ...]:
    ops = difflib.SequenceMatcher(None, q, found, autojunk=False).get_opcodes()
    return tuple(
        (" ".join(q[a:b]), " ".join(found[c:d])) for tag, a, b, c, d in ops if tag != "equal"
    )


def _fragments(quote: str) -> list[list[str]]:
    parts = _FRAGMENT_SPLIT.split(_ELLIPSIS.sub("\x00", quote))
    out = []
    for part in "\x00".join(parts).split("\x00"):
        toks = tokens(part)
        if len(toks) >= MIN_QUOTE_WORDS:
            out.append(toks)
    return out


def _by_band(hits: list[_Hit], cited: list[int]) -> tuple[_Hit, int]:
    scored = [(min(_band(p, cited) for p in h.pages), h) for h in hits]
    band, hit = min(scored, key=lambda x: (x[0], not x[1].exact))
    return hit, band


def _outcome_for_band(band: int) -> str:
    return ("QUOTE ON PAGE", "QUOTE NEARBY", "QUOTE ELSEWHERE")[band]


def _locate_quotation(
    sc: Sidecar, cited: list[int], fragments: list[list[str]]
) -> tuple[str, int | None, bool, tuple[tuple[str, str], ...], str]:
    """`(outcome, found index, differs, diff, cause)`: the worst outcome over the fragments."""
    worst: tuple[int, int | None, bool, tuple[tuple[str, str], ...]] = (-1, None, False, ())
    index: int | None
    for frag in fragments:
        hits = find_quote(sc, frag)
        if not hits:
            return "QUOTE NOT FOUND", None, False, (), ""
        hit, band = _by_band(hits, cited)
        found = min(hit.pages, key=lambda p: _band(p, cited) * 1000 + abs(p - cited[0]))
        if band > worst[0] or (band == worst[0] and not hit.exact):
            worst = (band, found, not hit.exact, hit.diff)
    band, index, differs, diff = worst
    return _outcome_for_band(band), index, differs, diff, ""


# --- paraphrase ------------------------------------------------------------------------------


def _claim_terms(claim: str, names: Collection[str]) -> tuple[set[str], set[str]]:
    bare = _CITE.sub(" ", claim)
    lex = lexicons()
    drop = {stem(w) for w in lex.reporting} | {stem(w) for w in names}
    terms = {s for s in stems(bare) if s not in drop}
    return terms, number_set(bare)


def rank_paraphrase(
    sc: Sidecar, claim: str, names: Collection[str]
) -> tuple[list[tuple[float, int, str]], str]:
    """`(score, page index, text)` of each passage that carries the claim's numbers and enough of
    its content words, best first; and the reason when the claim cannot be ranked."""
    terms, nums = _claim_terms(claim, names)
    need = min(MIN_SHARED, len(terms)) if nums else MIN_SHARED
    if len(terms) < max(need, 2):
        return [], "the claim has too few content words to match a passage"
    found: list[tuple[float, int, str]] = []
    for idx, page in enumerate(sc.pages, 1):
        sentences = [s.strip() for s in _SENTENCES.split(page) if s and s.strip()]
        units = sentences + [f"{a} {b}" for a, b in pairwise(sentences)]
        for unit in units:
            if nums and not nums <= number_set(unit):
                continue
            shared = terms & stems(unit)
            if len(shared) >= need and len(shared) / len(terms) >= MIN_COVERAGE:
                found.append((len(shared) / len(terms), idx, unit))
    found.sort(key=lambda x: (-x[0], len(x[2])))
    return found, ""


def _locate_paraphrase(
    sc: Sidecar, cited: list[int], claim: str, names: Collection[str]
) -> tuple[str, int | None, str, str]:
    ranked, why = rank_paraphrase(sc, claim, names)
    if why:
        return "LOCATOR NOT CHECKABLE", None, "", why
    if not ranked:
        return "NO MATCHING PASSAGE ON PAGE", None, "", ""
    best_band = min(_band(i, cited) for _s, i, _t in ranked)
    _score, index, text = next(r for r in ranked if _band(r[1], cited) == best_band)
    return _outcome_for_band(best_band), index, text, ""


# --- the locator check -----------------------------------------------------------------------


def locate_passage(
    sc: Sidecar,
    locator: Locator | None,
    claim_text: str,
    quotations: Sequence[str],
    *,
    names: Collection[str] = (),
) -> PassageResult:
    base: dict[str, Any] = {
        "layout": sc.layout,
        "sidecar_path": str(sc.path),
        "page_map": sc.page_map,
        "ocr": sc.ocr,
    }
    if locator is None:
        return not_checkable("no locator in the citation: there is no page to look at", **base)
    if locator.type != "page" and locator.type != "range":
        return not_checkable(
            f"locator type {locator.type} ({locator.value}) has no checker here", **base
        )
    cited, why = page_in_range(sc, locator)
    base["cited_page"] = locator.value
    if cited is None:
        return PassageResult("PAGE OUT OF RANGE", cause=why, **base)
    fragments = [f for q in quotations for f in _fragments(q)]
    differs, text = False, ""
    diff: tuple[tuple[str, str], ...] = ()
    if fragments:
        method = "quotation"
        outcome, index, differs, diff, cause = _locate_quotation(sc, cited, fragments)
        if sc.ocr and (outcome == "QUOTE NOT FOUND" or differs):
            outcome, cause = "QUOTE NOT FOUND", OCR_CAUSE
    else:
        method = "paraphrase"
        outcome, index, text, cause = _locate_paraphrase(sc, cited, claim_text, names)
        if outcome == "LOCATOR NOT CHECKABLE":
            return not_checkable(cause, **base)
        if sc.ocr and outcome == "NO MATCHING PASSAGE ON PAGE":
            cause = OCR_CAUSE
    window = ""
    if index is not None:
        window = _window_text(sc, _window(sc, cited if outcome == "QUOTE ON PAGE" else [index]))
        text = text or sc.pages[index - 1]
    return PassageResult(
        outcome,
        method=method,
        cause=cause,
        found_page=sc.printed_label(index) if index is not None else None,
        found_index=index,
        passage_text=text,
        window_text=window,
        differs=differs,
        quote_diff=[{"cited": c, "source": d} for c, d in diff],
        instruction_like=dataguard.instruction_like(window) if window else [],
        **base,
    )
