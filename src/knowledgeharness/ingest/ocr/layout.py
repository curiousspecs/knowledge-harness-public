"""Two columns read across: finding the gutter in the picture and the lines that cross it
(docs/spec/ocr.md, step 6).

A gutter is a vertical band with no ink on at least 90 % of the text lines, in the middle part of
the text block, with at least 30 % of the ink on each side. A page is `collapsed` when it has a
gutter and the read has words on both sides of it on at least 40 % of its lines (and at least
three), with at least three words a side on those lines, so a table with one-word cells is not
taken for two columns of prose.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from PIL import Image

from knowledgeharness.ingest.ocr.engine import Recognition

DARK = 128
CLEAR_LINES = 0.90  # a gutter column is clear on at least this share of the text lines
MIDDLE = (0.30, 0.70)  # the gutter's centre lies in this part of the text block's width
MIN_SIDE_INK = 0.30
MIN_LINES = 4
CROSSING_SHARE = 0.40
MIN_CROSSING = 3
MIN_WORDS_A_SIDE = 3


@dataclass(frozen=True)
class Gutter:
    left: int  # first clear pixel column, in the page picture's own coordinates
    right: int  # last clear pixel column

    @property
    def centre(self) -> float:
        return (self.left + self.right) / 2


def _bands(rows: bytes) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    start: int | None = None
    for y, v in enumerate(rows):
        if v and start is None:
            start = y
        elif not v and start is not None:
            out.append((start, y))
            start = None
    if start is not None:
        out.append((start, len(rows)))
    return out


def find_gutter(image: Image.Image, dpi: int) -> Gutter | None:
    ink = image.convert("L").point(lambda v: 255 if v < DARK else 0)
    box = ink.getbbox()
    if box is None:
        return None
    crop = ink.crop(box)
    width, height = crop.size
    bands = _bands(crop.resize((1, height), Image.Resampling.BOX).tobytes())
    if len(bands) < MIN_LINES or width < 16:
        return None
    inked = [0] * width
    for top, bottom in bands:
        cover = crop.crop((0, top, width, bottom)).resize((width, 1), Image.Resampling.BOX)
        for x, v in enumerate(cover.tobytes()):
            if v:
                inked[x] += 1
    limit = int(len(bands) * (1 - CLEAR_LINES))
    min_width = max(2, round(0.01 * dpi))
    weight = crop.resize((width, 1), Image.Resampling.BOX).tobytes()
    total = sum(weight) or 1
    best: tuple[int, int, int] | None = None  # width, start, end
    x = 0
    while x < width:
        if inked[x] > limit:
            x += 1
            continue
        end = x
        while end + 1 < width and inked[end + 1] <= limit:
            end += 1
        run = end - x + 1
        centre = (x + end) / 2
        left_ink = sum(weight[:x])
        right_ink = sum(weight[end + 1 :])
        if (
            run >= min_width
            and MIDDLE[0] * width <= centre <= MIDDLE[1] * width
            and left_ink / total >= MIN_SIDE_INK
            and right_ink / total >= MIN_SIDE_INK
            and (best is None or run > best[0])
        ):
            best = (run, x, end)
        x = end + 1
    if best is None:
        return None
    return Gutter(box[0] + best[1], box[0] + best[2])


def collapse_gutter(image: Image.Image, read: Recognition, dpi: int) -> Gutter | None:
    """The gutter the read crosses, or None when the page is not collapsed."""
    gutter = find_gutter(image, dpi)
    if gutter is None:
        return None
    lines = read.lines
    if len(lines) < MIN_LINES:
        return None
    left_counts: list[int] = []
    right_counts: list[int] = []
    for line in lines:
        left = sum(1 for w in line if w.centre < gutter.centre)
        right = sum(1 for w in line if w.centre > gutter.centre)
        if left and right:
            left_counts.append(left)
            right_counts.append(right)
    crossing = len(left_counts)
    if crossing < MIN_CROSSING or crossing / len(lines) < CROSSING_SHARE:
        return None
    if median(left_counts) < MIN_WORDS_A_SIDE or median(right_counts) < MIN_WORDS_A_SIDE:
        return None
    return gutter


def split_columns(image: Image.Image, gutter: Gutter) -> tuple[Image.Image, Image.Image]:
    """The page cut in the middle of the gutter: left column, right column."""
    cut = round(gutter.centre)
    box_left = (0, 0, cut, image.height)
    box_right = (cut, 0, image.width, image.height)
    left, right = image.crop(box_left), image.crop(box_right)
    left.info.update(image.info)
    right.info.update(image.info)
    return left, right
