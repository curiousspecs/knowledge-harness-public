"""The wiki's checks (docs/spec/memory-wiki.md section 5).

Each check is its own module-level function, so the T-KH-44 check can switch it off. A check
that cannot run is not a check that found nothing: the caller (`lint`) says "not checked".

The first group are CL's checks applied to page statements: the source exists, the page is in
range, a quotation is on the cited page word for word, then CL's deterministic pre-checks
(numbers, names, strength, scope) and a content-word support floor. Two further checks look for
a hedge the source has and the statement lost, and for two statements that disagree.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date

from knowledgeharness.claims.extract import quotations_in
from knowledgeharness.claims.prechecks import prechecks as claim_prechecks
from knowledgeharness.claims.textutil import lexicons, number_set, stems, tokens
from knowledgeharness.memory.pagefmt import ParsedPage, Statement
from knowledgeharness.memory.rawsrc import RawSource
from knowledgeharness.memory.store import Link

Sources = Mapping[str, RawSource | None]

SUPPORT_MIN = 0.5  # share of a statement's content stems the cited page must carry
SENTENCE_MATCH_MIN = 0.5  # share of stems for a page sentence to count as the one restated
NEAR_DUPLICATE_JACCARD = 0.7
CONTRADICTION_SHARED_MIN = 3
CONTRADICTION_OVERLAP = 0.6
OLD_AFTER_DAYS = 365
MIN_STEMS = 3

_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_LOG_HEAD = re.compile(r"^## \[(\d{4}-\d{2}-\d{2})\] ([a-z]+) \| (.+)$")
_INDEX_PATH = re.compile(r"\(`([^`]+)`\)")


@dataclass(frozen=True)
class Finding:
    code: str
    page: str
    detail: str = ""
    statement: str = ""
    other: str = ""  # the second page of a pair
    target: str = ""  # a link's target
    source: str = ""


def _f(code: str, page: ParsedPage, st: Statement | None = None, detail: str = "") -> Finding:
    return Finding(
        code,
        page.path,
        detail,
        st.text if st else "",
        source=st.anchor.source if st and st.anchor else "",
    )


def _cited_text(st: Statement, sources: Sources) -> tuple[RawSource, str] | None:
    """The source and the text the statement cites, or None if either cannot be had."""
    if st.anchor is None:
        return None
    src = sources.get(st.anchor.source)
    if src is None:
        return None
    text = src.page_text(st.anchor.page)
    return None if text is None else (src, text)


# -- anchors and structure ---------------------------------------------------------------------


def unanchored(page: ParsedPage) -> list[Finding]:
    return [_f("UNANCHORED STATEMENT", page, s) for s in page.statements if s.anchor is None]


def unstructured_lines(page: ParsedPage) -> list[Finding]:
    return [Finding("UNSTRUCTURED LINE", page.path, detail=text) for _n, text in page.unstructured]


# -- CL stage 2 and 3 on a statement -----------------------------------------------------------


def missing_sources(page: ParsedPage, sources: Sources) -> list[Finding]:
    return [
        _f("SOURCE NOT FOUND", page, s, f"no raw source {s.anchor.source!r}")
        for s in page.statements
        if s.anchor is not None and sources.get(s.anchor.source) is None
    ]


def pages_out_of_range(page: ParsedPage, sources: Sources) -> list[Finding]:
    out = []
    for s in page.statements:
        if s.anchor is None or s.anchor.page is None:
            continue
        src = sources.get(s.anchor.source)
        if src is not None and src.page_text(s.anchor.page) is None:
            out.append(_f("PAGE OUT OF RANGE", page, s, f"{src.id} has {len(src.pages)} page(s)"))
    return out


def _run_in(haystack: list[str], needle: list[str]) -> bool:
    n = len(needle)
    return any(haystack[i : i + n] == needle for i in range(len(haystack) - n + 1))


def quote_problems(st: Statement, sources: Sources) -> list[tuple[str, str]]:
    """`(code, detail)` for each quotation of three words or more that is not on the cited page
    word for word (case, punctuation and line breaks aside), and for a `quote` with none."""
    cited = _cited_text(st, sources)
    if cited is None or st.anchor is None or st.anchor.tag == "inferred":
        return []
    src, text = cited
    quotes = quotations_in(st.text)
    if st.anchor.tag == "quote" and not quotes:
        return [("NO QUOTATION IN QUOTE STATEMENT", "a quote statement must quote")]
    here = tokens(text)
    out: list[tuple[str, str]] = []
    for q in quotes:
        want = tokens(q)
        if _run_in(here, want):
            continue
        elsewhere = any(
            _run_in(tokens(p), want) for i, p in enumerate(src.pages, 1) if p is not text
        )
        out.append(("QUOTE ELSEWHERE" if elsewhere else "QUOTE NOT ON PAGE", q))
    return out


def quote_findings(page: ParsedPage, sources: Sources) -> list[Finding]:
    return [
        _f(code, page, s, detail)
        for s in page.statements
        for code, detail in quote_problems(s, sources)
    ]


def _known_names(page: ParsedPage, src: RawSource) -> Collection[str]:
    names = [*src.meta.get("author", "").split(), *src.id.split("-"), *page.title.split()]
    return [n for n in names if n]


def paraphrase_checkable(st: Statement, sources: Sources) -> tuple[RawSource, str] | None:
    if st.anchor is None or st.anchor.tag != "paraphrase":
        return None
    return _cited_text(st, sources)


def precheck_findings(page: ParsedPage, sources: Sources) -> list[Finding]:
    out: list[Finding] = []
    for s in page.statements:
        cited = paraphrase_checkable(s, sources)
        if cited is None:
            continue
        src, text = cited
        for found in claim_prechecks(s.text, text, known_names=_known_names(page, src)):
            out.append(_f(found.code, page, s, found.claim_span))
    return out


def support_findings(page: ParsedPage, sources: Sources) -> list[Finding]:
    out: list[Finding] = []
    for s in page.statements:
        cited = paraphrase_checkable(s, sources)
        if cited is None:
            continue
        want = stems(s.text)
        if len(want) < MIN_STEMS:
            continue
        share = len(want & stems(cited[1])) / len(want)
        if share < SUPPORT_MIN:
            out.append(_f("LOW SUPPORT", page, s, f"{share:.2f} of its content words on the page"))
    return out


def _hedges(text: str) -> set[str]:
    return set(tokens(text)) & set(lexicons().hedges)


def hedge_findings(page: ParsedPage, sources: Sources) -> list[Finding]:
    out: list[Finding] = []
    for s in page.statements:
        cited = paraphrase_checkable(s, sources)
        if cited is None:
            continue
        want = stems(s.text)
        if len(want) < MIN_STEMS:
            continue
        best, best_share = "", 0.0
        for sentence in _SENTENCE.split(cited[1]):
            share = len(want & stems(sentence)) / len(want)
            if share > best_share:
                best, best_share = sentence, share
        if best_share < SENTENCE_MATCH_MIN:
            continue
        held = _hedges(best)
        if held and not _hedges(s.text):
            out.append(_f("HEDGE DROPPED", page, s, "the source says: " + ", ".join(sorted(held))))
    return out


def statement_status(st: Statement, sources: Sources) -> str:
    """VERIFIED only for a `quote` whose source and page exist and whose every quotation is on
    that page word for word. Everything else is RELAYED (a paraphrase waits for the support
    judge, increment 8)."""
    if st.anchor is None or st.anchor.tag != "quote":
        return "RELAYED"
    if _cited_text(st, sources) is None or not quotations_in(st.text):
        return "RELAYED"
    return "RELAYED" if quote_problems(st, sources) else "VERIFIED"


# -- staleness ---------------------------------------------------------------------------------


def changed_sources(page: ParsedPage, sources: Sources) -> list[Finding]:
    out = []
    for sid, digest in sorted(page.sources_recorded().items()):
        src = sources.get(sid)
        if src is not None and digest and src.sha12 != digest:
            out.append(
                Finding(
                    "SOURCE CHANGED",
                    page.path,
                    f"{sid}: recorded {digest}, now {src.sha12}",
                    source=sid,
                )
            )
    return out


def superseded_sources(page: ParsedPage, sources: Sources) -> list[Finding]:
    out, seen = [], set()
    for s in page.statements:
        if s.anchor is None or s.anchor.source in seen:
            continue
        seen.add(s.anchor.source)
        src = sources.get(s.anchor.source)
        if src is not None and src.meta.get("superseded_by"):
            out.append(
                Finding(
                    "SOURCE SUPERSEDED",
                    page.path,
                    f"{src.id} is superseded by {src.meta['superseded_by']}",
                    source=src.id,
                )
            )
    return out


def old_page(page: ParsedPage, today: date) -> list[Finding]:
    raw = page.front.get("updated")
    try:
        updated = date.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError:
        updated = None
    if updated is not None and (today - updated).days > OLD_AFTER_DAYS:
        return [Finding("PAGE OLD", page.path, f"updated {updated.isoformat()}")]
    return []


# -- between pages -----------------------------------------------------------------------------


def orphan_pages(pages: Mapping[str, ParsedPage], links: Mapping[str, list[Link]]) -> list[Finding]:
    inbound: set[str] = set()
    for src, found in links.items():
        inbound.update(
            link.resolved
            for link in found
            if link.resolved is not None and link.resolved != src and not link.embed
        )
    return [
        Finding("ORPHAN PAGE", p, "no other page links to it")
        for p in sorted(pages)
        if p not in inbound
    ]


def dead_links(links: Mapping[str, list[Link]]) -> list[Finding]:
    return [
        Finding("DEAD LINK", page, f"{link.target} resolves to nothing", target=link.target)
        for page in sorted(links)
        for link in links[page]
        if link.resolved is None
    ]


def _page_stems(page: ParsedPage) -> set[str]:
    out: set[str] = set()
    for s in page.statements:
        out |= stems(s.text)
    return out


def near_duplicates(pages: Mapping[str, ParsedPage]) -> list[Finding]:
    paths = sorted(pages)
    sets = {p: _page_stems(pages[p]) for p in paths}
    out = []
    for i, a in enumerate(paths):
        for b in paths[i + 1 :]:
            sa, sb = sets[a], sets[b]
            if len(sa) < MIN_STEMS + 1 or len(sb) < MIN_STEMS + 1:
                continue
            jaccard = len(sa & sb) / len(sa | sb)
            if jaccard >= NEAR_DUPLICATE_JACCARD:
                out.append(Finding("NEAR-DUPLICATE PAGE", a, f"overlap {jaccard:.2f}", other=b))
    return out


def _negated(text: str) -> bool:
    return bool(set(tokens(text)) & lexicons().negators)


def contradictions(pages: Mapping[str, ParsedPage]) -> list[Finding]:
    items = [(p, s) for p in sorted(pages) for s in pages[p].statements if s.anchor is not None]
    out = []
    for i, (pa, sa) in enumerate(items):
        stems_a, nums_a = stems(sa.text), number_set(sa.text)
        for pb, sb in items[i + 1 :]:
            if sa.text == sb.text:
                continue
            stems_b = stems(sb.text)
            shared = stems_a & stems_b
            smaller = min(len(stems_a), len(stems_b))
            if (
                len(shared) < CONTRADICTION_SHARED_MIN
                or len(shared) / smaller < CONTRADICTION_OVERLAP
            ):
                continue
            nums_b = number_set(sb.text)
            by_number = bool(nums_a - nums_b) and bool(nums_b - nums_a)
            if not by_number and _negated(sa.text) == _negated(sb.text):
                continue
            how = "different numbers" if by_number else "one denies what the other states"
            assert sa.anchor is not None and sb.anchor is not None
            out.append(
                Finding(
                    "CONTRADICTION",
                    pa,
                    f"{how}: {sa.text!r} ({sa.anchor.source}) "
                    f"against {sb.text!r} ({sb.anchor.source})",
                    statement=sa.text,
                    other=pb,
                    source=sa.anchor.source,
                )
            )
    return out


# -- index and log -----------------------------------------------------------------------------


def index_findings(index_text: str, pages: Mapping[str, ParsedPage]) -> list[Finding]:
    listed = {
        m.group(1)
        for line in index_text.split("\n")
        if line.startswith("- ")
        for m in [_INDEX_PATH.search(line)]
        if m
    }
    out = [
        Finding("NOT IN INDEX", p, "index.md does not list it")
        for p in sorted(pages)
        if p not in listed
    ]
    out += [
        Finding("INDEX ENTRY WITHOUT PAGE", p, "index.md lists a page that is not there")
        for p in sorted(listed)
        if p not in pages
    ]
    return out


def log_findings(log_text: str) -> list[Finding]:
    out, last = [], ""
    for n, line in enumerate(log_text.split("\n"), 1):
        if not line.startswith("## "):
            continue
        m = _LOG_HEAD.match(line)
        if m is None:
            out.append(Finding("LOG MALFORMED", "log.md", f"line {n}: {line!r}"))
            continue
        if m.group(1) < last:
            out.append(Finding("LOG MALFORMED", "log.md", f"line {n}: date goes back from {last}"))
        last = max(last, m.group(1))
    return out
