"""Reading a deposited file as a document: its bytes, its pages, its text layer (docs/21 3.16).

A file is read for what it is, never for what it is called. `load_document` never raises on a
bad file: a file that cannot be read comes back with `kind` set and a `problem` saying why.
"""

from __future__ import annotations

import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PyPdfError

PAGE_BEARS_TEXT = 20  # characters: a page with at least this much has a text layer
FULL_AT = 0.95
NEAR_FULL_AT = 0.85
AUDIO_EXTENSIONS = frozenset({".wav", ".mp3", ".m4a", ".flac", ".ogg", ".aac", ".opus"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".m4v", ".mkv", ".webm", ".mov", ".avi", ".mpg", ".mpeg"})


@dataclass(frozen=True)
class TextLayer:
    band: str  # FULL, NEAR-FULL, "partial, N%" or NONE
    pct: float
    pages_with_text: int


@dataclass(frozen=True)
class Document:
    path: Path
    name: str
    sha256: str
    size: int
    kind: str  # pdf, epub, audio, video, empty, other
    pages: tuple[str, ...] = ()
    meta: dict[str, str] = field(default_factory=dict)
    creators: tuple[str, ...] = ()
    layer: TextLayer | None = None
    image_pages: int = 0
    ocr: bool = False  # `pages` were read by OCR, not taken from a text layer
    problem: str | None = None

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def text(self) -> str:
        return "\n".join(self.pages)


def text_layer(pages: Sequence[str]) -> TextLayer:
    """Share of pages bearing text (at least 20 characters): FULL from 95 %, NEAR-FULL from
    85 % (not queued for OCR), below that `partial, N%`."""
    n = len(pages)
    with_text = sum(1 for p in pages if len(p.strip()) >= PAGE_BEARS_TEXT)
    pct = 100.0 * with_text / n if n else 0.0
    if with_text == 0:
        band = "NONE"
    elif pct >= FULL_AT * 100:
        band = "FULL"
    elif pct >= NEAR_FULL_AT * 100:
        band = "NEAR-FULL"
    else:
        band = f"partial, {pct:.0f}%"
    return TextLayer(band, pct, with_text)


def image_only(doc: Document) -> bool:
    """A PDF whose pages carry images and no text layer at all: it needs OCR."""
    return (
        doc.kind == "pdf"
        and doc.page_count > 0
        and doc.layer is not None
        and doc.layer.pages_with_text == 0
        and doc.image_pages > 0
    )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _epub(data: bytes) -> tuple[tuple[str, ...], dict[str, str], tuple[str, ...]]:
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        container = ET.fromstring(z.read("META-INF/container.xml"))
        rootfile = next(e for e in container.iter() if _local(e.tag) == "rootfile")
        opf_path = rootfile.attrib["full-path"]
        opf = ET.fromstring(z.read(opf_path))
        base = opf_path.rsplit("/", 1)[0] + "/" if "/" in opf_path else ""
        meta: dict[str, str] = {}
        creators: list[str] = []
        manifest: dict[str, str] = {}
        spine: list[str] = []
        for el in opf.iter():
            tag = _local(el.tag)
            if tag == "title" and "title" not in meta:
                meta["title"] = (el.text or "").strip()
            elif tag == "creator" and el.text:
                creators.append(el.text.strip())
            elif tag == "date" and "date" not in meta:
                meta["date"] = (el.text or "").strip()
            elif tag == "identifier" and "identifier" not in meta:
                meta["identifier"] = (el.text or "").strip()
            elif tag == "item":
                manifest[el.attrib.get("id", "")] = el.attrib.get("href", "")
            elif tag == "itemref":
                spine.append(el.attrib.get("idref", ""))
        chapters = []
        for ref in spine:
            href = manifest.get(ref)
            if not href:
                continue
            xml = ET.fromstring(z.read(base + href))
            parts = [
                " ".join("".join(e.itertext()).split())
                for e in xml.iter()
                if _local(e.tag) in ("h1", "h2", "p")
            ]
            chapters.append("\n".join(p for p in parts if p))
        return tuple(chapters), meta, tuple(creators)


def _pdf(data: bytes) -> tuple[tuple[str, ...], dict[str, str], int]:
    reader = PdfReader(io.BytesIO(data))
    pages: list[str] = []
    images = 0
    for page in reader.pages:
        pages.append((page.extract_text() or "").strip("\n"))
        resources = page.get("/Resources")
        xobjects = resources.get_object().get("/XObject") if resources else None
        if xobjects is not None:
            images += sum(
                1
                for v in xobjects.get_object().values()
                if v.get_object().get("/Subtype") == "/Image"
            )
    meta = {str(k).lstrip("/").lower(): str(v) for k, v in (reader.metadata or {}).items()}
    return tuple(pages), meta, images


def is_video(path: Path, head: bytes) -> bool:
    """A container that carries pictures: a video extension, or a Matroska, MP4 or AVI signature
    under an extension that does not say audio."""
    ext = Path(path).suffix.lower()
    if ext in VIDEO_EXTENSIONS:
        return True
    signed = head[4:8] == b"ftyp" or head[:4] == b"\x1a\x45\xdf\xa3" or head[8:12] == b"AVI "
    return signed and ext not in AUDIO_EXTENSIONS


def _make(path: Path, data: bytes, kind: str, **kw: Any) -> Document:
    return Document(path=path, name=path.name, sha256=_sha(data), size=len(data), kind=kind, **kw)


def load_document(path: Path) -> Document:
    path = Path(path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        return Document(path, path.name, "", 0, "other", problem=f"cannot be read: {exc}")
    if not data:
        return _make(path, data, "empty", problem="the file is empty")
    if is_video(path, data[:16]):
        return _make(path, data, "video")
    if (data[:4] == b"RIFF" and data[8:12] == b"WAVE") or path.suffix.lower() in AUDIO_EXTENSIONS:
        return _make(path, data, "audio")
    if data[:5] == b"%PDF-":
        try:
            pages, meta, images = _pdf(data)
        except (PyPdfError, ValueError, KeyError, OSError, RecursionError) as exc:
            return _make(path, data, "other", problem=f"a PDF that cannot be read: {exc}")
        return _make(
            path, data, "pdf", pages=pages, meta=meta, layer=text_layer(pages), image_pages=images
        )
    if data[:2] == b"PK":
        try:
            chapters, meta, creators = _epub(data)
        except (zipfile.BadZipFile, KeyError, ET.ParseError, StopIteration) as exc:
            return _make(path, data, "other", problem=f"an archive that is not an EPUB: {exc}")
        return _make(
            path, data, "epub", pages=chapters, meta=meta, creators=creators,
            layer=text_layer(chapters),
        )  # fmt: skip
    head = re.sub(rb"\s+", b" ", data[:200]).decode("utf-8", "replace")[:60]
    return _make(path, data, "other", problem=f"not a PDF, EPUB or recording (starts {head!r})")
