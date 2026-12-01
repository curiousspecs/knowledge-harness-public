"""One page: skip text, render, read, turn if the read is not text, judge, second pass.

Every function that decides is a module-level name, so a test can switch it off (docs/spec/ocr.md,
"Per page").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import pypdfium2 as pdfium
from PIL import Image

from knowledgeharness.ingest.ocr import layout, quality
from knowledgeharness.ingest.ocr.engine import OcrEngine, Recognition

SKIP_TEXT_CHARS = 100  # a page with more text than this is copied, not read
MAX_EDGE_PX = 4200
MIN_DPI = 60
TURN_FACTOR, TURN_WORDS = 1.25, 5  # a turned read must beat the first by 25 % and 5 words
HINT_KEEP = 0.9  # a turned read the hint asked for keeps this share of the first read's words
COLUMN_KEEP = 0.9  # a column read is kept if it holds this share of the first read's good words
_DELIM = re.compile(r"^(===== PAGE \d+ =====)$", re.M)


@dataclass(frozen=True)
class OcrSettings:
    lang: str = "eng"
    dpi: int = 300
    budget_seconds: float | None = None


@dataclass(frozen=True)
class PageNote:
    page: int
    source: str  # "ocr" or "text-layer"
    rotation: int
    psm: int | None
    verdict: str
    tokens: int
    good: int
    ratio: float
    collapsed: bool
    second_pass: dict[str, Any] | None = None
    error: str | None = None

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "page": self.page, "source": self.source, "rotation": self.rotation,
            "psm": self.psm, "verdict": self.verdict, "tokens": self.tokens, "good": self.good,
            "ratio": self.ratio, "collapsed": self.collapsed, "second_pass": self.second_pass,
        }  # fmt: skip
        if self.error:
            out["error"] = self.error
        return out


@dataclass(frozen=True)
class PageResult:
    text: str
    note: PageNote


@dataclass
class _Read:
    rec: Recognition
    q: quality.Quality
    image: Image.Image
    rotation: int = 0
    psm: int = 3
    text: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


def render_dpi(width_pt: float, height_pt: float, settings: OcrSettings) -> int:
    """The settings' dpi, lowered so the longest edge is at most 4200 px, never below 60."""
    longest = max(width_pt, height_pt)
    cap = int(MAX_EDGE_PX * 72 / longest) if longest else settings.dpi
    return max(MIN_DPI, min(settings.dpi, cap))


def render(page: pdfium.PdfPage, dpi: int) -> Image.Image:
    image: Image.Image = page.render(scale=dpi / 72, grayscale=True).to_pil().convert("L")
    image.info["dpi"] = (dpi, dpi)
    return image


def native_text(page: pdfium.PdfPage) -> str:
    """The page's own text layer, as the renderer reads it."""
    textpage = page.get_textpage()
    try:
        return str(textpage.get_text_bounded())
    finally:
        textpage.close()


def ink_fraction(image: Image.Image) -> float:
    hist = image.convert("L").histogram()
    total = sum(hist)
    return sum(hist[:128]) / total if total else 0.0


def has_text_layer(native: str) -> bool:
    return len(native.strip()) > SKIP_TEXT_CHARS


def turning_allowed(lang: str) -> bool:
    """A page is only turned in a Latin script: the word score is not trusted elsewhere."""
    return quality.lang_is_latin(lang)


def hunt_wanted(q: quality.Quality) -> bool:
    """The first read is not plausible text: GARBLED, or LOW with mostly non-words."""
    return q.verdict == quality.GARBLED or (
        q.verdict == quality.LOW and q.ratio < quality.MIN_GOOD_RATIO
    )


def is_suspect(q: quality.Quality, collapsed: bool) -> bool:
    return collapsed or hunt_wanted(q)


def turn_accepted(first_score: int, turned_score: int) -> bool:
    """A blind turn (no hint) must beat the first read by 25 % and 5 words."""
    return turned_score >= max(first_score * TURN_FACTOR, first_score + TURN_WORDS)


def hint_accepted(first_score: int, turned: quality.Quality, turned_score: int) -> bool:
    """The engine's confident hint says the page is turned: take the turned read when it reads as
    text and has nearly as many good words. (A page set sideways reads as real words in a
    scrambled order, so the first read can look fine.)"""
    return turned.verdict == quality.OK and turned_score >= HINT_KEEP * first_score


def word_score(rec: Recognition, *, latin: bool) -> int:
    return sum(
        1
        for w in rec.words
        if w.conf >= quality.MIN_WORD_CONF
        and any(c.isalpha() for c in w.text)
        and quality.is_good_token(w.text, latin=latin)
    )


def _clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n")).strip("\n")
    return _DELIM.sub(r" \1", text)


def _turn(image: Image.Image, degrees: int) -> Image.Image:
    turned = image.rotate(-degrees, expand=True)  # clockwise
    turned.info.update(image.info)
    return turned


def _assess(rec: Recognition, settings: OcrSettings, ink: float) -> quality.Quality:
    return quality.assess_read(rec, lang=settings.lang, ink=ink)


def _turned_read(
    first: _Read, degrees: int, engine: OcrEngine, settings: OcrSettings, ink: float
) -> _Read:
    image = _turn(first.image, degrees)
    rec = engine.recognise(image, lang=settings.lang, psm=3)
    return _Read(rec, _assess(rec, settings, ink), image, degrees)


def _orient(first: _Read, engine: OcrEngine, settings: OcrSettings, ink: float) -> _Read:
    """The engine's hint first (taken when the turned read is as good), then, if the first read is
    not plausible text, 180, 90 and 270 degrees: the read with the most real words wins, if it
    beats the first by the margin."""
    latin = quality.lang_is_latin(settings.lang)
    first_score = word_score(first.rec, latin=latin)
    hint = engine.orientation(first.image)
    tried: list[int] = []
    best, best_score = first, first_score
    if hint in (90, 180, 270):
        tried.append(hint)
        turned = _turned_read(first, hint, engine, settings, ink)
        turned_score = word_score(turned.rec, latin=latin)
        if hint_accepted(first_score, turned.q, turned_score):
            return turned
        if turned_score > best_score:
            best, best_score = turned, turned_score
    if hunt_wanted(first.q):
        for degrees in [r for r in (180, 90, 270) if r not in tried]:
            turned = _turned_read(first, degrees, engine, settings, ink)
            score = word_score(turned.rec, latin=latin)
            if score > best_score:
                best, best_score = turned, score
            if turned.q.verdict == quality.OK:
                break
    if best is not first and turn_accepted(first_score, best_score):
        return best
    return first


def _second_pass(
    read: _Read, gutter: layout.Gutter | None, engine: OcrEngine, settings: OcrSettings, ink: float
) -> tuple[_Read, dict[str, Any]]:
    if gutter is not None:
        left, right = layout.split_columns(read.image, gutter)
        a = engine.recognise(left, lang=settings.lang, psm=4)
        b = engine.recognise(right, lang=settings.lang, psm=4)
        text = a.text.strip("\n") + "\n\n" + b.text.strip("\n")
        merged = Recognition(a.words + b.words)
        q = _assess(merged, settings, ink)
        kept = q.tokens > 0 and q.good >= COLUMN_KEEP * read.q.good
        if kept:
            return _Read(merged, q, read.image, read.rotation, 4, text), {
                "kind": "columns", "kept": True,
            }  # fmt: skip
        return read, {"kind": "columns", "kept": False}
    rec = engine.recognise(read.image, lang=settings.lang, psm=4)
    q = _assess(rec, settings, ink)
    if q.good > read.q.good:
        return _Read(rec, q, read.image, read.rotation, 4, rec.text), {"kind": "psm4", "kept": True}
    return read, {"kind": "psm4", "kept": False}


def _read_image(
    image: Image.Image, engine: OcrEngine, settings: OcrSettings, dpi: int
) -> tuple[str, PageNote]:
    ink = ink_fraction(image)
    rec = engine.recognise(image, lang=settings.lang, psm=3)
    read = _Read(rec, _assess(rec, settings, ink), image)
    if turning_allowed(settings.lang) and read.q.verdict != quality.BLANK:
        read = _orient(read, engine, settings, ink)
    # columns are only told from a read that is words: a smeared page has no reading order to lose
    gutter = None
    if read.q.ratio >= quality.MIN_GOOD_RATIO:
        gutter = layout.collapse_gutter(read.image, read.rec, dpi)
    collapsed = gutter is not None
    second: dict[str, Any] | None = None
    if is_suspect(read.q, collapsed):
        read, second = _second_pass(read, gutter, engine, settings, ink)
    text = read.text or read.rec.text
    note = PageNote(
        page=0, source="ocr", rotation=read.rotation, psm=read.psm, verdict=read.q.verdict,
        tokens=read.q.tokens, good=read.q.good, ratio=round(read.q.ratio, 4),
        collapsed=collapsed, second_pass=second,
    )  # fmt: skip
    return _clean(text), note


def read_page(
    page: pdfium.PdfPage, number: int, engine: OcrEngine, settings: OcrSettings
) -> PageResult:
    native = native_text(page)
    if has_text_layer(native):
        q = quality.assess(native, lang=settings.lang, ink=None)
        note = PageNote(
            number, "text-layer", 0, None, q.verdict, q.tokens, q.good, round(q.ratio, 4), False
        )
        return PageResult(_clean(native), note)
    width, height = page.get_size()
    dpi = render_dpi(width, height, settings)
    try:
        text, note = _read_image(render(page, dpi), engine, settings, dpi)
    except Exception as exc:  # one page failing must not end the run
        note = PageNote(
            number,
            "ocr",
            0,
            None,
            quality.ERROR,
            0,
            0,
            0.0,
            False,
            error=f"{type(exc).__name__}: {exc}",
        )
        return PageResult(f"[OCR ERROR page {number}]", note)
    return PageResult(text, PageNote(**{**note.__dict__, "page": number}))
