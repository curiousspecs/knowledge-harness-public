"""Layer 1, step C: compare, per aligned group, what each side says (FINDINGS section 7.3).

Any difference in any class is a CHANGED finding with its class, a direction where one is
defined, and both spans. No thresholds and no scores. The unit abstains (never passes) when a
lexicon is missing, the text is not in a covered language, it is mostly code or maths, the
alignment is below its floor, or extraction failed.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.rewrite import extract as ex
from knowledgeharness.rewrite.align import Alignment, align
from knowledgeharness.rewrite.lexicon import LexiconError, Lexicons, load_lexicons
from knowledgeharness.rewrite.text import prose_sentences, words

ALIGNMENT_FLOOR = 0.2
UNALIGNED_CEILING = 0.5
MOSTLY_PROSE = 0.3
LANGUAGE_FLOOR = 0.06
LANGUAGE_MIN_WORDS = 25
_ENGLISH = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "that",
        "was",
        "were",
        "has",
        "had",
        "with",
        "for",
        "as",
        "by",
        "are",
        "from",
        "this",
        "which",
        "it",
        "be",
        "been",
        "not",
        "but",
    ]
)


@dataclass(frozen=True)
class Finding:
    id: str
    cls: str
    verdict: str
    direction: str | None
    before_span: str | None
    after_span: str | None
    group: int
    layer: int = 1


@dataclass(frozen=True)
class Abstention:
    unit: str
    reason: str


@dataclass(frozen=True)
class GroupView:
    index: int
    kind: str
    before: list[str]
    after: list[str]
    before_idx: list[int] = field(default_factory=list)
    after_idx: list[int] = field(default_factory=list)


@dataclass
class Layer1Result:
    status: str = "ok"
    findings: list[Finding] = field(default_factory=list)
    abstentions: list[Abstention] = field(default_factory=list)
    groups: list[GroupView] = field(default_factory=list)
    alignment_quality: float | None = None
    unaligned_share: float | None = None


def _abstain(reason: str, groups: list[GroupView] | None = None) -> Layer1Result:
    return Layer1Result("ABSTAIN", [], [Abstention("all", reason)], groups or [])


def _spans(items: list[ex.Item]) -> str:
    return "; ".join(dict.fromkeys(i.span for i in items)) or ""


def _delta(removed: list[ex.Item], added: list[ex.Item]) -> int:
    return sum(i.rank or 0 for i in added) - sum(i.rank or 0 for i in removed)


def _diff(
    b: list[ex.Item], a: list[ex.Item], key: str = "key"
) -> tuple[list[ex.Item], list[ex.Item]]:
    cb = Counter(getattr(i, key) for i in b)
    ca = Counter(getattr(i, key) for i in a)
    rem_keys, add_keys = cb - ca, ca - cb
    removed, added = [], []
    for it in b:
        if rem_keys[getattr(it, key)] > 0:
            rem_keys[getattr(it, key)] -= 1
            removed.append(it)
    for it in a:
        if add_keys[getattr(it, key)] > 0:
            add_keys[getattr(it, key)] -= 1
            added.append(it)
    return removed, added


def _by_cls(items: list[ex.Item], cls: str) -> list[ex.Item]:
    return [i for i in items if i.cls == cls]


def _content(text: str, lex: Lexicons) -> set[str]:
    return {w for w in words(text) if w not in lex.stopwords}


def _forward_swap(b_text: str, a_text: str, lex: Lexicons) -> bool:
    """`A, then B` became `B, then A`: the sides of a forward-only connective swapped."""

    def split(text: str) -> tuple[set[str], set[str]] | None:
        for phrase in lex.forward_only:
            m = re.search(rf"\b{re.escape(phrase)}\b", text, re.I)
            if m:
                return _content(text[: m.start()], lex), _content(text[m.end() :], lex)
        return None

    sb, sa = split(b_text), split(a_text)
    if not sb or not sa:
        return False

    def sim(x: set[str], y: set[str]) -> float:
        return len(x & y) / len(x | y) if x | y else 0.0

    straight = sim(sb[0], sa[0]) + sim(sb[1], sa[1])
    swapped = sim(sb[0], sa[1]) + sim(sb[1], sa[0])
    return swapped > straight


def _lis_keep(seq: list[int]) -> set[int]:
    """Indexes of a longest increasing subsequence of `seq`."""
    import bisect

    tails: list[int] = []
    tail_idx: list[int] = []
    prev = [-1] * len(seq)
    for i, v in enumerate(seq):
        k = bisect.bisect_left(tails, v)
        if k == len(tails):
            tails.append(v)
            tail_idx.append(i)
        else:
            tails[k] = v
            tail_idx[k] = i
        prev[i] = tail_idx[k - 1] if k else -1
    keep: set[int] = set()
    i = tail_idx[-1] if tail_idx else -1
    while i != -1:
        keep.add(i)
        i = prev[i]
    return keep


def _group_findings(
    gi: int, b_text: str, a_text: str, b: list[ex.Item], a: list[ex.Item], lex: Lexicons
) -> list[tuple[str, str | None, str | None, str | None]]:
    """(class, direction, before span, after span) for one group."""
    out: list[tuple[str, str | None, str | None, str | None]] = []

    def emit(cls: str, direction: str | None, rem: list[ex.Item], add: list[ex.Item]) -> None:
        out.append((cls, direction, _spans(rem) or None, _spans(add) or None))

    for cls in ("quotation",):
        rem, add = _diff(_by_cls(b, cls), _by_cls(a, cls))
        if rem or add:
            emit(cls, "changed" if rem and add else "dropped" if rem else "added", rem, add)
    nb, na = _by_cls(b, "number"), _by_cls(a, "number")
    rem, add = _diff(nb, na)
    if rem or add:
        emit("number", "changed" if rem and add else "dropped" if rem else "added", rem, add)
    else:
        urem, uadd = _diff([i for i in nb if i.unit], [i for i in na if i.unit], key="unit")
        pb = Counter((i.key, i.unit) for i in nb)
        pa = Counter((i.key, i.unit) for i in na)
        if pb != pa:
            rem_i = [i for i in nb if (pb - pa)[(i.key, i.unit)] > 0]
            add_i = [i for i in na if (pa - pb)[(i.key, i.unit)] > 0]
            emit("unit", "changed", rem_i, add_i)
        del urem, uadd
    rem, add = _diff(_by_cls(b, "date"), _by_cls(a, "date"))
    if rem or add:
        emit("date", "changed" if rem and add else "dropped" if rem else "added", rem, add)
    rem, add = _diff(_by_cls(b, "entity"), _by_cls(a, "entity"))
    if rem or add:
        emit("entity", "changed" if rem and add else "dropped" if rem else "added", rem, add)
    rem, add = _diff(_by_cls(b, "negation"), _by_cls(a, "negation"))
    if rem or add:
        emit("negation", "dropped" if rem and not add else "added", rem, add)
    rem, add = _diff(_by_cls(b, "hedge"), _by_cls(a, "hedge"))
    if rem or add:
        d = _delta(rem, add)
        emit("hedge", "strengthened" if d > 0 else "weakened" if d < 0 else "changed", rem, add)
    rem, add = _diff(_by_cls(b, "quantifier"), _by_cls(a, "quantifier"))
    if rem or add:
        dq = _delta(rem, add)
        emit("quantifier", "widened" if dq > 0 else "narrowed" if dq < 0 else "changed", rem, add)
    rem, add = _diff(_by_cls(b, "causal"), _by_cls(a, "causal"))
    if rem or add:
        dc = (
            f"{rem[0].key} -> {add[0].key}"
            if rem and add
            else f"dropped: {rem[0].key}"
            if rem
            else f"added: {add[0].key}"
        )
        emit("causal", dc, rem, add)
    rem, add = _diff(_by_cls(b, "attribution"), _by_cls(a, "attribution"))
    if rem or add:
        if rem and add and rem[0].key.split("|")[0] == add[0].key.split("|")[0]:
            da = "strengthened" if (add[0].rank or 0) > (rem[0].rank or 0) else "weakened"
        elif rem and add:
            da = "moved"
        else:
            da = "lost" if rem else "added"
        emit("attribution", da, rem, add)
    tb = [i.key for i in _by_cls(b, "temporal")]
    ta = [i.key for i in _by_cls(a, "temporal")]
    if (tb != ta and Counter(tb) == Counter(ta)) or (
        tb == ta and len(tb) == 1 and tb[0] in {"then"} and _forward_swap(b_text, a_text, lex)
    ):
        out.append(("order", "swapped", b_text, a_text))
    elif tb != ta:
        rem, add = _diff(_by_cls(b, "temporal"), _by_cls(a, "temporal"))
        if rem or add:
            out.append(("order", "changed", _spans(rem) or None, _spans(add) or None))
    return out


def _language_problem(prose_words: list[str]) -> bool:
    if len(prose_words) < LANGUAGE_MIN_WORDS:
        return False
    return sum(1 for w in prose_words if w in _ENGLISH) / len(prose_words) < LANGUAGE_FLOOR


def _mostly_code(prose_chars: int, non_prose_chars: int) -> bool:
    return bool(non_prose_chars) and prose_chars < MOSTLY_PROSE * (prose_chars + non_prose_chars)


def _alignment_below_floor(al: Alignment) -> bool:
    return al.unaligned_share > UNALIGNED_CEILING or (
        any(g.before and g.after for g in al.groups) and al.quality < ALIGNMENT_FLOOR
    )


def compare(before: str, after: str, *, lexicons_dir: Path | None = None) -> Layer1Result:
    try:
        lex = load_lexicons(lexicons_dir)
    except LexiconError as exc:
        return _abstain(f"lexicon: {exc}")
    sb, np_b = prose_sentences(before, lex.abbreviations)
    sa, _np_a = prose_sentences(after, lex.abbreviations)
    # abstain rules 3 and 5
    prose_words = [w for s in sb + sa for w in words(s.text)]
    if _language_problem(prose_words):
        return _abstain("language not covered by the lexicons (not English)")
    prose_chars = sum(len(s.text) for s in sb)
    if _mostly_code(prose_chars, np_b):
        return _abstain("the unit is mostly code, maths, a table or references")
    if not sb and not sa:
        return _abstain("no prose to compare")
    al: Alignment = align(sb, sa, lex.stopwords)
    views = [
        GroupView(
            i,
            g.kind,
            [sb[k].text for k in g.before],
            [sa[k].text for k in g.after],
            list(g.before),
            list(g.after),
        )
        for i, g in enumerate(al.groups)
    ]
    res = Layer1Result(
        "ok", [], [], views, alignment_quality=al.quality, unaligned_share=al.unaligned_share
    )
    if _alignment_below_floor(al):
        return Layer1Result(
            "ABSTAIN",
            [],
            [Abstention("all", "alignment below the floor: the passage was restructured")],
            views,
            al.quality,
            al.unaligned_share,
        )
    ctx = ex.Context(lex, ex.proper_evidence([s.text for s in sb + sa]))
    n = 0
    checked = 0
    pending_cites: list[tuple[int, ex.Item, bool]] = []

    def new(cls: str, d: str | None, bs: str | None, as_: str | None, gi: int) -> None:
        nonlocal n
        n += 1
        res.findings.append(Finding(f"f{n}", cls, "CHANGED", d, bs, as_, gi))

    for gi, g in enumerate(al.groups):
        if not g.before:
            new("added", None, None, sa[g.after[0]].text, gi)
            continue
        if not g.after:
            new("dropped", None, sb[g.before[0]].text, None, gi)
            continue
        b_text = " ".join(sb[k].text for k in g.before)
        a_text = " ".join(sa[k].text for k in g.after)
        try:
            bi = [it for k in g.before for it in ex.extract_sentence(sb[k].text, ctx)]
            ai = [it for k in g.after for it in ex.extract_sentence(sa[k].text, ctx)]
        except Exception as exc:  # a crash is never a pass
            res.abstentions.append(Abstention(f"group {gi}", f"extraction failed: {exc}"))
            continue
        checked += 1
        crem, cadd = _diff(_by_cls(bi, "citation"), _by_cls(ai, "citation"))
        pending_cites += [(gi, it, True) for it in crem] + [(gi, it, False) for it in cadd]
        rest_b = [i for i in bi if i.cls != "citation"]
        rest_a = [i for i in ai if i.cls != "citation"]
        for cls, d, bs, as_ in _group_findings(gi, b_text, a_text, rest_b, rest_a, lex):
            new(cls, d, bs, as_, gi)
    # citations: a key that left one group and arrived in another has moved
    removed = [(g, it) for g, it, rem in pending_cites if rem]
    added = [(g, it) for g, it, rem in pending_cites if not rem]
    for g1, it in list(removed):
        for k, (g2, it2) in enumerate(added):
            if it2.key == it.key and g2 != g1:
                new("citation", "moved", it.span, it2.span, g1)
                removed.remove((g1, it))
                added.pop(k)
                break
    by_group: dict[int, list[tuple[bool, ex.Item]]] = {}
    for gr, it in removed:
        by_group.setdefault(gr, []).append((True, it))
    for gr, it in added:
        by_group.setdefault(gr, []).append((False, it))
    for gr, rows in sorted(by_group.items()):
        rem = [it for is_rem, it in rows if is_rem]
        add = [it for is_rem, it in rows if not is_rem]
        new(
            "citation",
            "changed" if rem and add else "dropped" if rem else "added",
            _spans(rem) or None,
            _spans(add) or None,
            gr,
        )
    # order of the sentences themselves
    both = [(i, g) for i, g in enumerate(al.groups) if g.before and g.after]
    seq = [min(g.after) for _i, g in sorted(both, key=lambda p: min(p[1].before))]
    keep = _lis_keep(seq)
    ordered = sorted(both, key=lambda p: min(p[1].before))
    for pos, (gi, g) in enumerate(ordered):
        if pos not in keep:
            new("order", "moved", sb[g.before[0]].text, sa[g.after[0]].text, gi)
    if checked == 0 and res.abstentions:
        res.status = "ABSTAIN"
    return res
