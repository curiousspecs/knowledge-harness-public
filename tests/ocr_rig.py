"""Test rig for local OCR (increment I2). Nothing here touches an account or the network.

Two kinds of engine reach the OCR code in tests:

- `StubEngine`: answers from the pixels it is given (a marker square tells it which way up the
  page is), so the page logic, the resume logic and the detectors are tested without Tesseract
  and run everywhere;
- the real Tesseract, found by `TesseractEngine.find()`; the tests that need it carry
  `needs_tesseract` and are skipped, with the reason stated, where the binary is missing.

`similarity` and `read_reference` are the scorer: only test code reads a fixture's truth files.
"""

from __future__ import annotations

import atexit
import difflib
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from knowledgeharness.ingest.ocr import Recognition, TesseractEngine, Word

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "fixtures"

needs_tesseract = pytest.mark.skipif(
    TesseractEngine.find() is None and not os.environ.get("KH_REQUIRE_TESSERACT"),
    reason=(
        "the Tesseract binary was not found (looked on PATH, in TESSERACT_CMD and in the usual "
        "Windows install folder); install it from the system package manager to run the "
        "engine tests (the logic tests run without it)"
    ),
)

GOOD_TEXT = (
    "The harbour board met on a wet Tuesday to consider the state of the lamp at the north "
    "mole and the keeper reported that the oil had burned unevenly for three weeks."
)
JUNK_TEXT = (
    "xqzv brtlkj wvnxzt qqkdr pfftzk hhgrs mnbvcx zzqwk ltkrnb qwrtpsd vbnmkl xcvbnm "
    "grtswq plkmnb tzxcvq wqzxcv bnmqwr sdfghk"
)
UPRIGHT, UPSIDE_DOWN, BLANK_PAGE = "upright", "upside-down", "blank"


def words_of(
    lines: Sequence[str], *, x: int = 40, y: int = 40, step: int = 30, conf: float = 90.0
) -> tuple[Word, ...]:
    """Words laid out one line under another, ten pixels a character."""
    out: list[Word] = []
    for n, line in enumerate(lines):
        left = x
        for w in line.split():
            out.append(Word(w, conf, left, y + n * step, 10 * len(w), 20, 1, 1, n + 1))
            left += 10 * len(w) + 10
    return tuple(out)


def recognition(text: str, *, conf: float = 90.0) -> Recognition:
    return Recognition(words_of(text.splitlines() or [""], conf=conf))


def wrapped(text: str, per_line: int = 8) -> list[str]:
    ws = text.split()
    return [" ".join(ws[i : i + per_line]) for i in range(0, len(ws), per_line)]


class StubEngine:
    """An engine that never runs Tesseract. `read(image, lang, psm)` decides the answer; every
    call is logged in `calls` as (kind, psm, width)."""

    name = "stub 1.0"

    def __init__(
        self,
        read: Callable[[Image.Image, str, int], Recognition] | None = None,
        *,
        hint: int | None = None,
    ) -> None:
        self._read = read or upright_reader
        self.hint = hint
        self.calls: list[tuple[str, int, int]] = []

    def recognise(self, image: Image.Image, *, lang: str, psm: int) -> Recognition:
        self.calls.append(("read", psm, image.width))
        return self._read(image, lang, psm)

    def orientation(self, image: Image.Image) -> int | None:
        self.calls.append(("osd", 0, image.width))
        return self.hint

    @property
    def reads(self) -> int:
        return sum(1 for kind, _, _ in self.calls if kind == "read")


def marker_state(image: Image.Image) -> str:
    """The stand-in for reading: which way up a marker page is."""
    g = image.convert("L")
    w, h = g.size
    top_left = g.getpixel((20, 20))
    bottom_right = g.getpixel((w - 20, h - 20))
    assert isinstance(top_left, int) and isinstance(bottom_right, int)
    if top_left < 60 and bottom_right > 200:
        return UPRIGHT
    if bottom_right < 60 and top_left > 200:
        return UPSIDE_DOWN
    return BLANK_PAGE


def upright_reader(image: Image.Image, lang: str, psm: int) -> Recognition:
    state = marker_state(image)
    if state == UPRIGHT:
        return recognition("\n".join(wrapped(GOOD_TEXT)))
    if state == UPSIDE_DOWN:
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)
    return Recognition(())


def marker_page(state: str, size: tuple[int, int] = (360, 480)) -> Image.Image:
    img = Image.new("L", size, 255)
    d = ImageDraw.Draw(img)
    if state == UPRIGHT:
        d.rectangle((10, 10, 60, 60), fill=0)
    elif state == UPSIDE_DOWN:
        d.rectangle((size[0] - 60, size[1] - 60, size[0] - 10, size[1] - 10), fill=0)
    return img


def _text_page_pdf(text: str) -> bytes:
    """A one-page PDF (360 x 480 pt) with `text` set in Helvetica 10 pt: a real text layer."""
    import textwrap

    lines: list[str] = []
    for para in text.split("\n"):
        lines += textwrap.wrap(para, 58) or [""]
    esc = [ln.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for ln in lines]
    body = "BT /F1 10 Tf 12 TL 30 450 Td " + " T* ".join(f"({ln}) Tj" for ln in esc) + " ET"
    stream = body.encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 360 480] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for n, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % n + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return out


def scan_pdf(path: Path, pages: Sequence[Image.Image | str]) -> Path:
    """A PDF whose pages are images (no text layer), or, for a string, a page of real text.
    An image page is as many points wide and high as the image has pixels."""
    import io

    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter()
    for item in pages:
        if isinstance(item, str):
            data = _text_page_pdf(item)
        else:
            buf = io.BytesIO()
            item.convert("RGB").save(buf, format="PDF", resolution=72.0)
            data = buf.getvalue()
        writer.add_page(PdfReader(io.BytesIO(data)).pages[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


def columns_image(
    *,
    lines: int = 12,
    gutter: int = 6,
    heading: bool = False,
    seed: int = 3,
    size: tuple[int, int] = (766, 600),
) -> Image.Image:
    """Two columns of 'words' (black bars of varied length) with a clear gutter between them."""
    import random

    rnd = random.Random(seed)
    img = Image.new("L", size, 255)
    d = ImageDraw.Draw(img)
    left0, left1 = 40, 380
    right0, right1 = left1 + gutter, 726
    y = 60
    if heading:
        d.rectangle((left0, y, right1, y + 12), fill=0)
        y += 40
    for _ in range(lines):
        for x0, x1 in ((left0, left1), (right0, right1)):
            x = x0
            while True:
                wlen = rnd.randrange(18, 46)
                if x + wlen > x1:
                    break
                d.rectangle((x, y, x + wlen, y + 10), fill=0)
                x += wlen + rnd.randrange(7, 12)
        y += 30
    return img


def single_column_image(*, lines: int = 12, seed: int = 5) -> Image.Image:
    import random

    rnd = random.Random(seed)
    img = Image.new("L", (766, 600), 255)
    d = ImageDraw.Draw(img)
    y = 60
    for _ in range(lines):
        x = 40
        while True:
            wlen = rnd.randrange(18, 46)
            if x + wlen > 726:
                break
            d.rectangle((x, y, x + wlen, y + 10), fill=0)
            x += wlen + rnd.randrange(7, 12)
        y += 30
    return img


def read_reference(path: Path) -> dict[int, str]:
    """The pages of a truth file's `===== PAGE N =====` text."""
    return pages_of(path.read_text(encoding="utf-8"))


def pages_of(raw: str) -> dict[int, str]:
    parts = re.split(r"^===== PAGE (\d+) =====$", raw, flags=re.M)
    return {int(parts[i]): parts[i + 1].strip("\n") for i in range(1, len(parts), 2)}


_CACHE: dict[tuple[str, str], object] = {}


def short_dir() -> Path:
    """A new empty folder with a short path, removed when the test run ends."""
    root = Path(tempfile.mkdtemp(prefix="kho"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    return root


def cached(key: str, make: Callable[[], object]) -> object:
    """Run `make` once per test process. The key carries the detector switches in force, so a
    run made with a detector off is never served to a run made with it on."""
    full = (key, os.environ.get("KH_TEST_DISABLE", ""))
    if full not in _CACHE:
        _CACHE[full] = make()
    return _CACHE[full]


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+(?:['\u2019-][^\W_]+)*", text.lower())


def similarity(a: str, b: str) -> float:
    """Word-sequence similarity in 0..1: a page read in the wrong order or half read scores low."""
    wa, wb = _words(a), _words(b)
    if not wa and not wb:
        return 1.0
    return difflib.SequenceMatcher(None, wa, wb, autojunk=False).ratio()
