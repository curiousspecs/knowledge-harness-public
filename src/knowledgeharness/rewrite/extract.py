"""Layer 1, step B: what each sentence says, by class (FINDINGS section 7.3). Rules only.

Every `extract_*` function returns a list of `Item`s found in one sentence's text and never
changes it; `blank` takes the found text out so a later class does not read it again (the
quotation is not also a set of numbers, a date is not also a number). The functions are looked
up by name at call time, so a test can replace one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from knowledgeharness.rewrite.lexicon import Lexicons
from knowledgeharness.rewrite.spans import Span, find_spans

_TOKEN = re.compile(r"[A-Za-z][A-Za-z’'\-]*|\d+(?:[.,]\d+)*")
_DETERMINERS = frozenset(
    [
        "the",
        "a",
        "an",
        "this",
        "that",
        "these",
        "those",
        "its",
        "their",
        "his",
        "her",
        "our",
        "my",
        "of",
        "in",
        "on",
        "at",
        "by",
        "for",
        "with",
        "to",
        "from",
    ]
)
_ORD_DET = frozenset(
    [
        "the",
        "a",
        "an",
        "its",
        "their",
        "his",
        "her",
        "our",
        "my",
        "this",
        "that",
        "these",
        "those",
        "each",
        "every",
    ]
)
_PARTICLES = frozenset({"of", "de", "van", "von", "der", "den", "la", "le", "di", "du", "da"})


@dataclass(frozen=True)
class Item:
    cls: str
    key: str
    span: str
    start: int = 0
    end: int = 0
    rank: int | None = None
    unit: str | None = None


@dataclass(frozen=True)
class Context:
    lex: Lexicons
    proper: frozenset[str]  # lower-case words seen capitalised in mid-sentence, in either text


def blank(text: str, items: list[Item]) -> str:
    out = list(text)
    for it in items:
        for i in range(it.start, min(it.end, len(out))):
            out[i] = " "
    return "".join(out)


def _tokens(text: str) -> list[tuple[str, int, int]]:
    return [(m.group(), m.start(), m.end()) for m in _TOKEN.finditer(text)]


# --- quotations, citations, markup -------------------------------------------------------------


def extract_quotations(text: str, spans: list[Span]) -> list[Item]:
    return [
        Item("quotation", s.text[1:-1], s.text, s.start, s.end)
        for s in spans
        if s.type == "quotation" and s.text[:1] in ("“", '"')
    ]


def _norm_work(raw: str) -> str:
    s = raw.strip().lower()
    s = re.sub(r"^(?:see|cf\.|e\.g\.,)\s+", "", s)
    s = re.sub(r"\b(?:pp?\.)\s*", "", s)
    return re.sub(r"\s+", " ", s).strip(" ,")


def citation_keys(text: str) -> list[str]:
    """The normalised keys of the citations in `text` (a work with its locator, a Pandoc key,
    a LaTeX key, a footnote mark). Used by the gate and by tests."""
    return [it.key for it in extract_citations(text, find_spans(text))]


def base_key(key: str) -> str:
    """A citation key without its locator: `smith 2011, 12` -> `smith 2011`."""
    return key.split(",")[0].strip()


def extract_citations(text: str, spans: list[Span]) -> list[Item]:
    out: list[Item] = []
    for s in spans:
        if s.type != "citation" or re.match(r"\[\^[^\]]+\]:", s.text):
            continue
        t = s.text
        if t.startswith("(") and t.endswith(")"):
            for part in t[1:-1].split(";"):
                out.append(Item("citation", _norm_work(part), t, s.start, s.end))
        elif t.startswith("[^"):
            out.append(Item("citation", t[1:-1].lower(), t, s.start, s.end))
        elif t.startswith("\\"):
            for k in re.search(r"\{([^}]*)\}", t).group(1).split(","):  # type: ignore[union-attr]
                out.append(Item("citation", "@" + k.strip(), t, s.start, s.end))
        else:
            segs = re.split(r";", t.strip("[]"))
            for part in segs:
                out.append(Item("citation", _norm_work(part), t, s.start, s.end))
    return out


def mask_markup(text: str, spans: list[Span]) -> str:
    """The sentence with quotations, citations, code, maths and link targets taken out
    (link text stays), length preserved."""
    chars = list(text)
    for s in spans:
        if s.type == "link":
            m = re.match(r"!?\[(.*?)\]", s.text, re.S)
            keep = m.group(1) if m and not s.text.startswith("<") else ""
            repl = (keep + " " * len(s.text))[: len(s.text)]
        elif re.match(r"\[\^[^\]]+\]:", s.text):
            continue
        else:
            repl = " " * len(s.text)
        chars[s.start : s.end] = list(repl)
    return "".join(chars)


# --- dates --------------------------------------------------------------------------------------


def extract_dates(w: str, lex: Lexicons) -> list[Item]:
    out: list[Item] = []
    taken: list[tuple[int, int]] = []

    def add(m: re.Match[str], key: str) -> None:
        if any(m.start() < e and m.end() > s for s, e in taken):
            return
        taken.append((m.start(), m.end()))
        out.append(Item("date", key, m.group(), m.start(), m.end()))

    months = "|".join(sorted((x.capitalize() for x in lex.months), key=len, reverse=True))
    year = r"(?:1[0-9]|20)\d\d"
    for m in re.finditer(r"\b\d{4}-\d{2}-\d{2}\b", w):
        add(m, "iso:" + m.group())
    day = r"\d{1,2}(?:st|nd|rd|th)?"
    full = rf"\b(?:{day}\s+)?(?:{months})\b\.?(?:\s+{day}\b)?(?:,?\s+{year}\b)?"
    for m in re.finditer(full, w):
        mon = re.search(rf"(?:{months})", m.group())
        if mon is None:
            continue
        has_num = bool(re.search(r"\d", m.group()))
        if mon.group() == "May" and not has_num:
            continue
        add(m, "m:" + re.sub(r"\s+", " ", m.group().lower().rstrip(".")))
    for m in re.finditer(r"\b(?:1[0-9]|20)\d0s\b", w):
        add(m, "dec:" + m.group())
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)[- ]century\b", w, re.I):
        add(m, "cent:" + m.group(1))
    for word, n in lex.ordinals.items():
        for m in re.finditer(rf"\b{word}[- ]century\b", w, re.I):
            add(m, f"cent:{n}")
    for m in re.finditer(rf"(?<![\d,.]){year}(?!\d|,\d|\.\d)", w):
        add(m, "y:" + m.group())
    return out


# --- numbers ------------------------------------------------------------------------------------

_DIGITS = re.compile(
    r"(?<![\w.,])(?P<cur>[$£€])?(?P<n>\d{1,3}(?:,\d{3})+|\d+)(?P<dec>\.\d+)?"
    r"(?P<ord>st|nd|rd|th)?(?P<pct>\s?%)?"
)


def _norm_value(text: str) -> str:
    d = Decimal(text)
    return format(d.normalize(), "f") if d != d.to_integral() else str(int(d))


def _relation(w: str, start: int, lex: Lexicons) -> tuple[str, int]:
    before = w[:start].lower()
    for phrase, sym in sorted(lex.comparators.items(), key=lambda kv: -len(kv[0])):
        m = re.search(rf"(?<![\w]){re.escape(phrase)}[\s-]*$", before)
        if m:
            return sym, m.start()
    m = re.search(r"([A-Za-z.]+)\s*$", before)
    if m and m.group(1) in lex.approximators:
        return "~", m.start()
    return "=", start


def _unit_after(w: str, end: int, lex: Lexicons) -> tuple[str | None, int]:
    m = re.match(r"\s*(percentage points?|per cent)\b", w[end:], re.I)
    if m:
        return lex.units.get(m.group(1).lower()), end + m.end()
    m = re.match(r"\s*([A-Za-z%]+)", w[end:])
    if m:
        unit = lex.units.get(m.group(1).lower())
        if unit is not None:
            return unit, end + m.end()
    return None, end


def _word_run_value(run: list[str], lex: Lexicons) -> int | None:
    total = current = 0
    for tok in run:
        if tok in lex.cardinals:
            current += lex.cardinals[tok]
        elif tok == "hundred":
            current = (current or 1) * 100
        elif tok in lex.scales:
            total += (current or 1) * lex.scales[tok]
            current = 0
        elif tok == "dozen":
            current = (current or 1) * lex.dozen
        elif tok == "and":
            continue
        else:
            return None
    return total + current


def extract_numbers(w: str, lex: Lexicons) -> list[Item]:
    out: list[Item] = []
    taken: list[tuple[int, int]] = []

    def free(s: int, e: int) -> bool:
        return not any(s < te and e > ts for ts, te in taken)

    for m in _DIGITS.finditer(w):
        if re.match(r"[A-Za-z]", w[m.end() : m.end() + 1]):
            continue
        s, e = m.start(), m.end()
        text = m.group("n").replace(",", "") + (m.group("dec") or "")
        value = _norm_value(text)
        unit: str | None = None
        sc = re.match(r"\s*(thousand|million|billion|hundred)\b", w[e:])
        if sc:
            value = _norm_value(str(Decimal(text) * lex.scales.get(sc.group(1), 100)))
            e += sc.end()
        if m.group("ord"):
            value = "ord" + value
        if m.group("pct"):
            unit = "%"
        elif m.group("cur"):
            unit = lex.currency.get(m.group("cur"))
        else:
            unit, e = _unit_after(w, e, lex)
        rel, s2 = _relation(w, s, lex)
        if free(s2, e):
            taken.append((s2, e))
            out.append(Item("number", f"{rel}|{value}", w[s2:e], s2, e, unit=unit))
    toks = _tokens(w)
    i = 0
    while i < len(toks):
        word, s, e = toks[i]
        parts = word.lower().split("-")
        low = word.lower()
        prev = toks[i - 1][0].lower() if i else ""
        first = low.split("-")[0]
        if first in lex.fractions and (
            first in ("half", "quarter", "quarters", "thirds")
            or prev in ("a", "an", "one", "two", "three")
        ):
            if free(s, e):
                taken.append((s, e))
                out.append(Item("number", "=|" + lex.fractions[first], word, s, e))
            i += 1
            continue
        if low in lex.ordinals and prev not in ("at", "in") and not low.endswith("century"):
            nxt = w[e:].lstrip().lower()
            if re.match(r"[a-z]", nxt) and not nxt.startswith("century") and free(s, e):
                taken.append((s, e))
                out.append(Item("number", f"=|ord{lex.ordinals[low]}", word, s, e))
            i += 1
            continue
        if all(p in lex.cardinals or p in lex.scales or p in ("dozen",) for p in parts):
            run: list[str] = []
            j = i
            while j < len(toks):
                wj = toks[j][0].lower()
                ps = wj.split("-")
                if all(p in lex.cardinals or p in lex.scales or p == "dozen" for p in ps):
                    run += ps
                    j += 1
                elif (
                    wj == "and"
                    and run
                    and j + 1 < len(toks)
                    and toks[j + 1][0].lower().split("-")[0] in lex.cardinals
                    and run[-1] in ("hundred", "thousand", "million")
                ):
                    run.append("and")
                    j += 1
                else:
                    break
            end = toks[j - 1][2]
            nxt = toks[j][0].lower() if j < len(toks) else ""
            if run == ["one"] and (prev in lex.one_before or nxt in lex.one_after):
                i = j
                continue
            val = _word_run_value(run, lex)
            if val is not None and free(s, end):
                unit, end2 = _unit_after(w, end, lex)
                rel, s2 = _relation(w, s, lex)
                if free(s2, end2):
                    taken.append((s2, end2))
                    out.append(Item("number", f"{rel}|{val}", w[s2:end2], s2, end2, unit=unit))
            i = j
            continue
        i += 1
    return sorted(out, key=lambda it: it.start)


# --- entities -----------------------------------------------------------------------------------


def extract_entities(w: str, ctx: Context) -> list[Item]:
    lex = ctx.lex
    toks = _tokens(w)
    out: list[Item] = []
    i = 0
    while i < len(toks):
        word = toks[i][0]
        if not word[0].isupper():
            i += 1
            continue
        j = i
        seq = [i]
        while j + 1 < len(toks):
            nw = toks[j + 1][0]
            gap = w[toks[j][2] : toks[j + 1][1]]
            if gap.strip() != "" or "," in gap:
                break
            if nw[0].isupper():
                seq.append(j + 1)
                j += 1
            elif nw.lower() in _PARTICLES and j + 2 < len(toks) and toks[j + 2][0][0].isupper():
                seq += [j + 1, j + 2]
                j += 2
            else:
                break
        i = j + 1
        names = [toks[k][0] for k in seq]
        lead = bool(seq) and seq[0] == 0
        while names and names[0].lower() in lex.stopwords:
            names.pop(0)
            seq.pop(0)
            lead = False
        if not names or (len(names) == 1 and names[0] == "I"):
            continue
        key = re.sub(r"['’]s$", "", " ".join(names).lower())
        acronym = len(names) == 1 and names[0].isupper() and len(names[0]) > 1
        if len(names) == 1 and lead and not acronym and key not in ctx.proper:
            continue
        a, b = toks[seq[0]][1], toks[seq[-1]][2]
        out.append(Item("entity", key, w[a:b], a, b))
    return out


# --- word classes -------------------------------------------------------------------------------


def extract_negation(w: str, lex: Lexicons) -> list[Item]:
    toks = _tokens(w)
    out = []
    for i, (word, s, e) in enumerate(toks):
        low = word.lower().replace("’", "'")
        nxt = toks[i + 1][0].lower() if i + 1 < len(toks) else ""
        if low == "not" and nxt == "only":
            continue
        hit = (
            low in lex.negators
            or low.endswith(lex.neg_suffix)
            or (low in lex.fail_to and nxt == "to")
        )
        if hit:
            out.append(Item("negation", "neg", word, s, e))
    return out


def extract_hedges(w: str, lex: Lexicons) -> list[Item]:
    out = []
    for word, s, e in _tokens(w):
        low = word.lower()
        if low in lex.hedges and not (word == "May" and re.match(r"\s+\d", w[e : e + 4])):
            out.append(Item("hedge", str(lex.hedges[low]), word, s, e, rank=lex.hedges[low]))
        elif low in lex.boosters:
            out.append(Item("hedge", str(lex.boosters[low]), word, s, e, rank=lex.boosters[low]))
    return out


def extract_quantifiers(w: str, lex: Lexicons) -> list[Item]:
    out = []
    for word, s, e in _tokens(w):
        low = word.lower()
        if low in lex.determiners:
            out.append(
                Item(
                    "quantifier", f"q{lex.determiners[low]}", word, s, e, rank=lex.determiners[low]
                )
            )
        elif low in lex.frequency:
            out.append(
                Item("quantifier", f"f{lex.frequency[low]}", word, s, e, rank=lex.frequency[low])
            )
        elif low in lex.restrictors:
            out.append(Item("quantifier", "only", word, s, e, rank=0))
    return out


def _phrase_rx(phrase: str) -> str:
    return r"(?<![\w])" + r"\s+".join(re.escape(p) for p in phrase.split()) + r"(?![\w])"


_TEMPORAL_TAG = {
    "then": "then", "subsequently": "then", "later": "then", "followed by": "then", "after": "then",
    "before": "before", "prior to": "before", "earlier": "before", "previously": "before",
}  # fmt: skip


def extract_connectives(w: str, lex: Lexicons) -> list[Item]:
    """Causal, correlational, contrastive and conditional connectives (class `causal`), and the
    temporal ones in text order (class `temporal`)."""
    out: list[Item] = []
    low = w.lower()
    for klass, phrases in lex.connectives.items():
        for phrase in sorted(phrases, key=len, reverse=True):
            for m in re.finditer(_phrase_rx(phrase), low):
                if klass == "temporal":
                    tag = _TEMPORAL_TAG.get(phrase, phrase)
                    out.append(Item("temporal", tag, w[m.start() : m.end()], m.start(), m.end()))
                else:
                    out.append(Item("causal", klass, w[m.start() : m.end()], m.start(), m.end()))
    return sorted(out, key=lambda it: it.start)


def extract_attribution(w: str, lex: Lexicons) -> list[Item]:
    toks = _tokens(w)
    out: list[Item] = []
    for m in re.finditer(r"\baccording to\b\s+((?:[A-Z][\w’'\-]*\s?)+)", w):
        out.append(
            Item(
                "attribution",
                f"{m.group(1).strip().lower()}|0",
                m.group().strip(),
                m.start(),
                m.end(),
            )
        )
    for i, (word, s, e) in enumerate(toks):
        low = word.lower()
        if low not in lex.reporting:
            continue
        rank = lex.reporting[low]
        prev = toks[i - 1][0] if i else ""
        j = i - 1
        while j >= 0 and toks[j][0].lower().endswith("ly"):
            j -= 1
        prev = toks[j][0] if j >= 0 else ""
        pl = prev.lower()
        if pl in ("is", "are", "was", "were", "been", "be", "as"):
            subject = "impersonal"
        elif pl in lex.first_person:
            subject = "we"
        elif prev and prev[0].isupper() and pl not in lex.stopwords:
            k = j
            while (
                k - 1 >= 0
                and toks[k - 1][0][0].isupper()
                and toks[k - 1][0].lower() not in lex.stopwords
            ):
                k -= 1
            subject = " ".join(t[0] for t in toks[k : j + 1]).lower()
        elif prev and pl not in _DETERMINERS and pl not in lex.stopwords and j >= 0:
            subject = "other"
        else:
            continue
        out.append(Item("attribution", f"{subject}|{rank}", f"{subject} {word}", s, e, rank=rank))
    return out


def proper_evidence(sentences: list[str]) -> frozenset[str]:
    """Lower-case forms of words that appear capitalised somewhere other than at the start
    of a sentence: the only evidence a lone sentence-initial word is a name."""
    found: set[str] = set()
    for text in sentences:
        toks = _tokens(text)
        for i, (word, _s, _e) in enumerate(toks):
            if i and word[0].isupper():
                found.add(word.lower())
    return frozenset(found)


def extract_sentence(text: str, ctx: Context) -> list[Item]:
    spans = find_spans(text)
    items = extract_quotations(text, spans) + extract_citations(text, spans)
    w = mask_markup(text, spans)
    w = re.sub(r"\[\d+\]", lambda m: " " * len(m.group()), w)
    dates = extract_dates(w, ctx.lex)
    w = blank(w, dates)
    nums = extract_numbers(w, ctx.lex)
    w = blank(w, nums)
    items += dates + nums
    items += extract_entities(w, ctx)
    items += extract_attribution(w, ctx.lex)
    items += extract_negation(w, ctx.lex)
    items += extract_hedges(w, ctx.lex)
    items += extract_quantifiers(w, ctx.lex)
    items += extract_connectives(w, ctx.lex)
    return items
