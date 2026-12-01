"""Rebuild fixtures/ocr-01 (input files, plus the truth files derived from the same text).

Everything is generated from the text in this file, which was written for this fixture: the
harbour, its board, its keeper and its lamp are invented, and no third-party text is used. Each
page is rendered to a bitmap with Pillow and stored in the PDF as an image, so the PDFs have no
text layer. Needs Pillow, pypdf and the DejaVu Serif font (the Debian `fonts-dejavu-core`
package; the path is FONT below). Run: python build_ocr01.py

Planted faults (pages of `ledger_scan.pdf`):
  page 2  stored upside down (rotated 180 degrees);
  page 3  set in two columns with a narrow gutter, so a row-wise read interleaves the columns;
  page 4  blank (scanner back side, a few specks);
  page 5  a short title leaf: fewer than 15 words, a LOW page and nothing worse;
  page 6  stored sideways (rotated 90 degrees clockwise, a landscape page);
  page 7  damaged: the same kind of prose at one seventh of the resolution, which reads as junk (GARBLED).
`greek_leaf.pdf`: two Greek pages; the second is stored upside down and must be left as it lies
(no turning for a non-Latin script).
"""

from __future__ import annotations

import io
import json
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parents[1] / "ocr-01"
INP = ROOT / "input"
TRU = ROOT / "truth"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
DPI = 200
W, H = 1165, 1654  # A5 at 200 dpi
SIZE = 30
LEAD = 46
MARGIN = 100

LEDGER = "ledger_scan.pdf"
GREEK = "greek_leaf.pdf"

P1 = (
    "The harbour board met on a wet Tuesday to consider the state of the lamp at the north mole. "
    "The keeper, a patient man named Orsolo Vane, reported that the oil had burned unevenly for "
    "three weeks and that the wick trimmer had been mislaid twice. Members asked whether a "
    "second lamp might be fitted to the south pier at a cost the board could bear. The clerk was "
    "instructed to write to the supplier, to ask for a price in writing, and to report back "
    "before the end of the quarter. Nothing further was decided, and the meeting closed at four."
)
P2 = (
    "At the following meeting the clerk read out the supplier's letter. A lamp of the larger "
    "pattern would cost eleven pounds, with a copper reflector, and could be delivered by the "
    "carrier on the first Friday of the month. The treasurer observed that the board's account "
    "stood lower than at this time last year, and proposed that the matter wait for the autumn "
    "tides. Mr Vane said that a dark pier in autumn was a poor saving, and the chairman agreed "
    "to put the order to a vote before the close of business."
)
P3_LEFT = (
    "Tide tables for the north mole are posted each Monday on the board outside the keeper's "
    "cottage. The high water at the spring tides stands nearly a fathom above the pier head, and "
    "boats of shallow draught may cross the bar for two hours either side of it. At the neap "
    "tides the bar dries, and the fishing boats wait in the outer roads until the flood has run "
    "an hour. Strangers are advised to ask the keeper before attempting the passage after dark."
)
P3_RIGHT = (
    "Signal flags are kept in the locker beneath the lamp room. A red flag over a white flag "
    "means that the channel is closed to all vessels, and a white flag alone means that a pilot "
    "is on his way. The keeper hoists the flags at the first light and lowers them at dusk. A "
    "boat in need of help should show a lantern from the stern and sound the bell, and the "
    "keeper will answer with two short strokes of the horn, which means that he has seen it."
)
P5 = "Ledger of the North Mole Lamp, 1894 to 1911, kept for the Harbour Board"
P6 = (
    "The oil account for the year shows a steady rise in the winter quarter, when the lamp was "
    "lit for fourteen hours in the day. The keeper kept a tally of the cans in a small book, "
    "and the clerk checked it against the carrier's bills on the last day of each month. Two "
    "cans were found to be short in January, and the carrier made good the loss without dispute."
)
P7 = (
    "A memorandum from the surveyor, dated in the spring, advised the board that the stonework "
    "of the north mole had begun to settle at the seaward end. He recommended that the gap be "
    "filled with rubble and grouted at the first dry spell, and that the lamp be moved back "
    "from the edge until the work was done. The board thanked him and asked for his estimate."
)
GR1 = (
    "Η επιτροπή του λιμένα συνεδρίασε την Τρίτη για να εξετάσει την κατάσταση του φάρου. "
    "Ο φύλακας ανέφερε ότι το λάδι έκαιγε άνισα επί τρεις εβδομάδες και ότι το ψαλίδι του "
    "φυτιλιού είχε χαθεί δύο φορές. Ο γραμματέας έλαβε εντολή να γράψει στον προμηθευτή και "
    "να ζητήσει γραπτώς την τιμή ενός δεύτερου φαναριού για τον νότιο μώλο."
)
GR2 = (
    "Στην επόμενη συνεδρίαση ο γραμματέας διάβασε την επιστολή του προμηθευτή. Ένα φανάρι "
    "μεγαλύτερου τύπου θα κόστιζε έντεκα λίρες και θα παραδινόταν με τον αγωγέα την πρώτη "
    "Παρασκευή του μήνα. Ο ταμίας παρατήρησε ότι ο λογαριασμός της επιτροπής ήταν χαμηλότερος "
    "από πέρσι και πρότεινε να περιμένει το θέμα μέχρι τις φθινοπωρινές παλίρροιες."
)


def _font() -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT, SIZE)


def _wrap(text: str, width: int, font: ImageFont.FreeTypeFont) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if font.getlength(trial) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _blank() -> Image.Image:
    return Image.new("L", (W, H), 255)


def _draw(img: Image.Image, lines: list[str], x: int, y: int) -> None:
    d = ImageDraw.Draw(img)
    font = _font()
    for i, line in enumerate(lines):
        d.text((x, y + i * LEAD), line, font=font, fill=0)


def page_plain(text: str) -> tuple[Image.Image, list[str]]:
    img = _blank()
    lines = _wrap(text, W - 2 * MARGIN, _font())
    _draw(img, lines, MARGIN, 150)
    return img, lines


def page_two_columns(left: str, right: str) -> tuple[Image.Image, list[str], list[str]]:
    """Tight leading and a gutter of 3 px: Tesseract's own layout step reads the rows across."""
    img = _blank()
    gutter, lead = 3, 34
    col = (W - 2 * 70 - gutter) // 2
    ll = _wrap(left, col, _font())
    rl = _wrap(right, col, _font())
    d = ImageDraw.Draw(img)
    font = _font()
    for i, line in enumerate(ll):
        d.text((70, 150 + i * lead), line, font=font, fill=0)
    for i, line in enumerate(rl):
        d.text((70 + col + gutter, 150 + i * lead), line, font=font, fill=0)
    return img, ll, rl


def page_speckled() -> Image.Image:
    rnd = random.Random(7)
    img = _blank()
    d = ImageDraw.Draw(img)
    for _ in range(14):
        x, y = rnd.randrange(W), rnd.randrange(H)
        d.point((x, y), fill=150)
    return img


def page_short(text: str) -> Image.Image:
    img = _blank()
    big = ImageFont.truetype(FONT, 46)
    d = ImageDraw.Draw(img)
    y = 520
    for line in _wrap(text, W - 2 * MARGIN, big):
        d.text((MARGIN, y), line, font=big, fill=0)
        y += 66
    return img


def page_damaged(text: str) -> Image.Image:
    """The same kind of page printed at one seventh of the resolution and blown back up, so
    Tesseract returns many tokens and most of them are junk."""
    img, _ = page_plain(text)
    return img.resize((W // 7, H // 7), Image.BOX).resize((W, H), Image.NEAREST)


def to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def write_pdf(path: Path, images: list[Image.Image]) -> None:
    """One image per page, no text layer; a page is its image's size at DPI in points. Pillow
    writes each page, pypdf joins them with no document information."""
    writer = PdfWriter()
    for img in images:
        buf = io.BytesIO()
        img.convert("L").save(buf, format="PDF", resolution=DPI)
        writer.add_page(PdfReader(io.BytesIO(buf.getvalue())).pages[0])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as fh:
        writer.write(fh)


def main() -> None:
    p1, p1_lines = page_plain(P1)
    p2, p2_lines = page_plain(P2)
    p3, p3l, p3r = page_two_columns(P3_LEFT, P3_RIGHT)
    p4 = page_speckled()
    p5 = page_short(P5)
    p6, p6_lines = page_plain(P6)
    p7 = page_damaged(P7)
    ledger = [
        p1,
        p2.rotate(180),
        p3,
        p4,
        p5,
        p6.rotate(-90, expand=True),  # stored sideways, clockwise
        p7,
    ]
    g1, g1_lines = page_plain(GR1)
    g2, g2_lines = page_plain(GR2)
    greek = [g1, g2.rotate(180)]
    write_pdf(INP / LEDGER, ledger)
    write_pdf(INP / GREEK, greek)

    def para(lines: list[str]) -> str:
        return "\n".join(lines)

    ref_ledger = {
        1: para(p1_lines),
        2: para(p2_lines),
        3: para(p3l) + "\n" + para(p3r),
        4: "",
        5: P5,
        6: para(p6_lines),
        7: None,
    }
    TRU.mkdir(parents=True, exist_ok=True)
    out = []
    for n in range(1, 8):
        text = ref_ledger[n]
        if text is None:
            out.append(f"===== PAGE {n} =====\n[damaged page: no reference text is claimed]\n")
        else:
            out.append(f"===== PAGE {n} =====\n{text}\n")
    (TRU / "ocr-reference.txt").write_text("".join(out), encoding="utf-8", newline="\n")
    greek_ref = (
        f"===== PAGE 1 =====\n{para(g1_lines)}\n"
        f"===== PAGE 2 =====\n[stored upside down: left as it lies, no reference text is claimed]\n"
    )
    (TRU / "greek-reference.txt").write_text(greek_ref, encoding="utf-8", newline="\n")
    truth = {
        "fixture": "ocr-01",
        "files": {
            LEDGER: {
                "pages": 7,
                "lang": "eng",
                "plants": {
                    "upside_down": [2],
                    "two_column": [3],
                    "blank": [4],
                    "short_leaf": [5],
                    "sideways": [6],
                    "damaged": [7],
                },
                "turn_to_read": {"2": 180, "6": 270},
                "verdicts": {
                    "1": "OK", "2": "OK", "3": "OK", "4": "BLANK", "5": "LOW", "6": "OK",
                    "7": "GARBLED",
                },
                "columns": {"3": {"left_lines": len(p3l), "right_lines": len(p3r)}},
            },
            GREEK: {
                "pages": 2,
                "lang": "ell",
                "plants": {"upside_down_non_latin": [2]},
                "turn_to_read": {},
                "verdicts": {"1": "OK", "2": "not GARBLED"},
            },
        },
    }  # fmt: skip
    (TRU / "TRUTH.json").write_text(
        json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    sys.exit(main())
