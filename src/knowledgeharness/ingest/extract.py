"""Text and figure extraction from a PDF with a text layer into the page-delimited sidecar
(ingestion step 14; docs/21 3.16).

`_extracts/<stem>/text.txt` holds every page after a `===== PAGE N =====` line, with
`text.meta.json` beside it (page count, OCR flag, source hash). `<stem>.md` holds the text with
each figure and its printed caption; figures are written as `pNNNN-figMM.<ext>`. A page-sized
scan, an image under 80 px and an image already written (the same object) are not figures. A
figure in an encoding this does not write is listed in the result, never silently dropped.
"""

from __future__ import annotations

import json
import re
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path

import pypdf
from pypdf import PdfReader
from pypdf.generic import StreamObject

from knowledgeharness.ingest.pdfdoc import Document

MIN_FIGURE_PX = 80
_DELIM = re.compile(r"^===== PAGE (\d+) =====$", re.M)
_CAPTION = re.compile(r"^((?:Figure|Fig\.|Table|Plate)\s+\d+[.:].*)$", re.M | re.I)


def sidecar_text(pages: list[str] | tuple[str, ...]) -> str:
    return "".join(f"===== PAGE {n} =====\n{text}\n" for n, text in enumerate(pages, 1))


def delimiter_problem(text: str, page_count: int) -> str | None:
    """The sidecar must carry exactly one delimiter per page, numbered 1 to N in order."""
    numbers = [int(m.group(1)) for m in _DELIM.finditer(text)]
    if numbers != list(range(1, page_count + 1)):
        return f"{len(numbers)} page delimiters ({numbers[:8]}...) for a file of {page_count} pages"
    return None


@dataclass(frozen=True)
class Figure:
    page: int
    index: int
    ext: str
    data: bytes
    caption: str | None


@dataclass
class Extraction:
    files: list[Path] = field(default_factory=list)
    pages: int = 0
    figures: int = 0
    skipped: list[str] = field(default_factory=list)
    problem: str | None = None


def _png(width: int, height: int, channels: int, raw: bytes) -> bytes:
    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body) & 0xFFFFFFFF
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    stride = width * channels
    rows = b"".join(b"\x00" + raw[y * stride : (y + 1) * stride] for y in range(height))
    colour = {1: 0, 3: 2}[channels]
    header = struct.pack(">IIBBBBB", width, height, 8, colour, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")
    )  # fmt: skip


def _num(obj: StreamObject, key: str) -> int:
    value = obj.get(key, 0)
    return int(value) if isinstance(value, int) else 0


def _filters(obj: StreamObject) -> list[str]:
    raw = obj.get("/Filter", [])
    return [str(f) for f in (raw if isinstance(raw, list) else [raw])]


def _encode(obj: StreamObject) -> tuple[str, bytes] | str:
    """(extension, bytes) in the figure's native form, or the reason it cannot be written."""
    filters = _filters(obj)
    if filters and filters[-1] == "/DCTDecode" and len(filters) == 1:
        return "jpg", bytes(obj._data)
    if filters and filters[-1] == "/JPXDecode" and len(filters) == 1:
        return "jp2", bytes(obj._data)
    space = str(obj.get("/ColorSpace"))
    bits = _num(obj, "/BitsPerComponent")
    channels = {"/DeviceRGB": 3, "/DeviceGray": 1}.get(space)
    if channels is None or bits != 8 or any(f in ("/DCTDecode", "/JPXDecode") for f in filters):
        return f"colour space {space}, {bits} bits, filters {filters}"
    width, height = _num(obj, "/Width"), _num(obj, "/Height")
    raw = bytes(obj.get_data())
    if len(raw) != width * height * channels:
        return "pixel data does not match the declared size"
    return "png", _png(width, height, channels, raw)


def _full_page_scan(width: int, height: int, page: pypdf.PageObject, has_text: bool) -> bool:
    box = page.mediabox
    page_ratio = float(box.width) / float(box.height) if float(box.height) else 0.0
    ratio = width / height if height else 0.0
    return (not has_text) or (abs(ratio - page_ratio) < 0.03 * page_ratio and height >= 1000)


def figures(path: Path, pages: tuple[str, ...]) -> tuple[list[Figure], list[str]]:
    reader = PdfReader(str(path))
    out: list[Figure] = []
    skipped: list[str] = []
    seen: set[int] = set()
    for number, page in enumerate(reader.pages, 1):
        resources = page.get("/Resources")
        xobjects = resources.get_object().get("/XObject") if resources else None
        if xobjects is None:
            continue
        text = pages[number - 1] if number <= len(pages) else ""
        captions = _CAPTION.findall(text)
        index = 0
        for ref in xobjects.get_object().values():
            obj = ref.get_object()
            if not isinstance(obj, StreamObject) or obj.get("/Subtype") != "/Image":
                continue
            ident = getattr(ref, "idnum", id(obj))
            if ident in seen:
                continue
            seen.add(ident)
            width, height = _num(obj, "/Width"), _num(obj, "/Height")
            if min(width, height) < MIN_FIGURE_PX:
                continue
            if _full_page_scan(width, height, page, len(text.strip()) >= 20):
                continue
            encoded = _encode(obj)
            if isinstance(encoded, str):
                skipped.append(f"page {number}: figure not written ({encoded})")
                continue
            index += 1
            caption = captions[index - 1].strip() if index <= len(captions) else None
            out.append(Figure(number, index, encoded[0], encoded[1], caption))
    return out, skipped


def extract_pdf(doc: Document, stage: Path, stem: str) -> Extraction:
    """Write the sidecar files for `doc` under `stage/<stem>/`. Nothing is written when the
    delimiters do not equal the page count."""
    result = Extraction(pages=doc.page_count)
    text = sidecar_text(doc.pages)
    problem = delimiter_problem(text, doc.page_count)
    if problem:
        result.problem = problem
        return result
    folder = Path(stage) / stem
    folder.mkdir(parents=True, exist_ok=True)
    figs, skipped = figures(doc.path, doc.pages)
    result.skipped = skipped
    names: dict[int, list[Figure]] = {}
    for fig in figs:
        name = f"p{fig.page:04d}-fig{fig.index:02d}.{fig.ext}"
        (folder / name).write_bytes(fig.data)
        result.files.append(folder / name)
        names.setdefault(fig.page, []).append(fig)
    result.figures = len(figs)
    (folder / "text.txt").write_text(text, encoding="utf-8", newline="\n")
    meta = {
        "page_count": doc.page_count,
        "ocr": False,
        "source": doc.name,
        "source_sha256": doc.sha256,
        "extractor": f"pypdf {pypdf.__version__}",
        "text_layer": doc.layer.band if doc.layer else None,
        "figures": [
            {
                "file": f"p{f.page:04d}-fig{f.index:02d}.{f.ext}",
                "page": f.page,
                "caption": f.caption,
            }
            for f in figs
        ],
    }
    (folder / "text.meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    md = [f"# {stem}\n", f"Source: {doc.name} (sha256 {doc.sha256})\n"]
    for n, page_text in enumerate(doc.pages, 1):
        md.append(f"## Page {n}\n\n{page_text}\n")
        for fig in names.get(n, []):
            label = fig.caption or "no printed caption"
            md.append(f"![{label}](p{fig.page:04d}-fig{fig.index:02d}.{fig.ext})\n\n{label}\n")
    (folder / f"{stem}.md").write_text("\n".join(md), encoding="utf-8", newline="\n")
    result.files += [folder / "text.txt", folder / "text.meta.json", folder / f"{stem}.md"]
    return result
