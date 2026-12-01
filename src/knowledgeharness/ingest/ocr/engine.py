"""The recognition engine: Tesseract through its command line (docs/spec/ocr.md).

`OcrEngine` is what the page logic needs: read an image into words with their boxes and
confidences, and say which way up a page is. `TesseractEngine` is the one engine built. It runs
the binary single-threaded so the same pixels always give the same text.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Self

from PIL import Image

WINDOWS_INSTALLS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)
OSD_MIN_CONFIDENCE = 1.5  # below this the orientation hint is not offered
CALL_TIMEOUT = 600.0


class EngineError(RuntimeError):
    """The engine could not read an image (or cannot read the language asked for)."""


@dataclass(frozen=True)
class Word:
    text: str
    conf: float
    left: int
    top: int
    width: int
    height: int
    block: int
    par: int
    line: int

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def centre(self) -> float:
        return self.left + self.width / 2


def _line_key(w: Word) -> tuple[int, int, int]:
    return (w.block, w.par, w.line)


@dataclass(frozen=True)
class Recognition:
    """The words of one read, in reading order as the engine gave them."""

    words: tuple[Word, ...]

    @property
    def lines(self) -> list[tuple[Word, ...]]:
        out: list[list[Word]] = []
        seen: dict[tuple[int, int, int], int] = {}
        for w in self.words:
            key = _line_key(w)
            if key not in seen:
                seen[key] = len(out)
                out.append([])
            out[seen[key]].append(w)
        return [tuple(sorted(line, key=lambda w: w.left)) for line in out]

    @property
    def text(self) -> str:
        """Lines as the engine broke them; a blank line where a paragraph or block changes."""
        parts: list[str] = []
        previous: tuple[int, int] | None = None
        for line in self.lines:
            here = (line[0].block, line[0].par)
            if previous is not None and here != previous:
                parts.append("")
            parts.append(" ".join(w.text for w in line))
            previous = here
        return "\n".join(parts)


class OcrEngine(Protocol):
    name: str

    def recognise(self, image: Image.Image, *, lang: str, psm: int) -> Recognition: ...

    def orientation(self, image: Image.Image) -> int | None:
        """Degrees to turn the page clockwise to bring it upright (90, 180 or 270), or None when
        the engine has no confident hint or says it is upright."""
        ...


def _find_binary() -> str | None:
    override = os.environ.get("TESSERACT_CMD")
    if override and Path(override).is_file():
        return override
    on_path = shutil.which("tesseract")
    if on_path:
        return on_path
    for candidate in WINDOWS_INSTALLS:
        if Path(candidate).is_file():
            return candidate
    return None


class TesseractEngine:
    def __init__(self, binary: str, version: str) -> None:
        self.binary = binary
        self.version = version
        self.name = f"tesseract {version}"

    @classmethod
    def find(cls) -> Self | None:
        binary = _find_binary()
        if binary is None:
            return None
        try:
            done = subprocess.run(
                [binary, "--version"], capture_output=True, text=True, timeout=30, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        first = (done.stdout or done.stderr).splitlines()
        match = re.search(r"tesseract\s+v?([\w.\-]+)", first[0], re.I) if first else None
        if done.returncode != 0 or match is None:
            return None
        return cls(binary, match.group(1))

    def _env(self) -> dict[str, str]:
        env = dict(os.environ)
        env["OMP_THREAD_LIMIT"] = "1"
        return env

    def _run(self, args: Sequence[str], image: Image.Image) -> str:
        dpi = int(image.info.get("dpi", (300, 300))[0]) or 300
        with tempfile.TemporaryDirectory(prefix="khocr") as tmp:
            png = Path(tmp) / "page.png"
            image.save(png, format="PNG", dpi=(dpi, dpi))
            cmd = [self.binary, str(png), "stdout", "--dpi", str(dpi), *args]
            try:
                done = subprocess.run(
                    cmd, capture_output=True, env=self._env(), timeout=CALL_TIMEOUT, check=False
                )
            except (OSError, subprocess.SubprocessError) as exc:
                raise EngineError(f"tesseract could not run: {exc}") from exc
        if done.returncode != 0:
            err = done.stderr.decode("utf-8", "replace").strip().splitlines()
            raise EngineError(f"tesseract failed ({done.returncode}): {err[-1] if err else ''}")
        return done.stdout.decode("utf-8", "replace")

    def preflight(self, lang: str) -> None:
        """Raise EngineError when a language asked for is not installed."""
        listed = subprocess.run(
            [self.binary, "--list-langs"], capture_output=True, text=True, check=False, timeout=30
        )
        have = {ln.strip() for ln in listed.stdout.splitlines()[1:]}
        missing = [part for part in lang.split("+") if part not in have]
        if missing:
            raise EngineError(f"language data not installed: {', '.join(missing)}")

    def recognise(self, image: Image.Image, *, lang: str, psm: int) -> Recognition:
        tsv = self._run(["-l", lang, "--psm", str(psm), "tsv"], image)
        words: list[Word] = []
        for row in tsv.splitlines()[1:]:
            cells = row.split("\t", 11)
            if len(cells) < 12 or cells[0] != "5":
                continue
            text = cells[11].strip()
            if not text:
                continue
            try:
                words.append(
                    Word(
                        text, float(cells[10]), int(cells[6]), int(cells[7]), int(cells[8]),
                        int(cells[9]), int(cells[2]), int(cells[3]), int(cells[4]),
                    )
                )  # fmt: skip
            except ValueError:
                continue
        return Recognition(tuple(words))

    def orientation(self, image: Image.Image) -> int | None:
        try:
            out = self._run(["--psm", "0"], image)
        except EngineError:
            return None  # no orientation data, or too little text for it
        turn = re.search(r"^Rotate:\s*(\d+)", out, re.M)
        conf = re.search(r"^Orientation confidence:\s*([\d.]+)", out, re.M)
        if not turn or not conf or float(conf.group(1)) < OSD_MIN_CONFIDENCE:
            return None
        degrees = int(turn.group(1)) % 360
        return degrees if degrees in (90, 180, 270) else None
