"""Page-text sidecars in both layouts, and the map from printed page to PDF page (KH-03).

`_extracts/<stem>/text.txt` with `text.meta.json` (page count, OCR flag, printed page map) is the
current layout; `_text/<stem>.txt` is the older flat one, with the printed page read from the
folio line at the foot of each page. Pages are delimited by `===== PAGE N =====`. Both layouts
are looked in; the result says which answered.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.claims.textutil import tokens

_DELIM = re.compile(r"^===== PAGE (\d+) =====[ \t]*$", re.M)
_FOLIO = re.compile(r"^(?:\d{1,4}|(?=[ivxl])(?:xl|l?x{0,3})(?:ix|iv|v?i{0,3}))$", re.I)


def _extracts_path(root: Path, stem: str) -> Path | None:
    p = root / "_extracts" / stem / "text.txt"
    return p if p.is_file() else None


def _flat_path(root: Path, stem: str) -> Path | None:
    p = root / "_text" / f"{stem}.txt"
    return p if p.is_file() else None


@dataclass
class Sidecar:
    layout: str  # extracts or flat
    path: Path
    pages: list[str]  # body text of each PDF page, folio line removed
    labels: list[str]  # printed label of each PDF page
    page_map: str  # map, folio, folio-inferred, record-first-page, index-fallback
    ocr: bool = False
    _tok: list[tuple[list[str], int]] = field(default_factory=list, repr=False)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def printed_label(self, index: int) -> str:
        return self.labels[index - 1]

    def index_of(self, label: str) -> int | None:
        want = label.strip().lower()
        for i, lab in enumerate(self.labels, 1):
            if lab.lower() == want:
                return i
        return None

    def page_tokens(self) -> list[tuple[str, int]]:
        """Every token of the source with the PDF page it is on (one pass, cached)."""
        if not self._tok:
            self._tok = [(tokens(t), i) for i, t in enumerate(self.pages, 1)]
        return [(tok, i) for toks, i in self._tok for tok in toks]


@dataclass(frozen=True)
class SidecarLookup:
    sidecar: Sidecar | None
    layout: str | None
    tried: tuple[str, ...]
    problem: str | None = None


def _split_pages(raw: str) -> tuple[list[str], str | None]:
    marks = list(_DELIM.finditer(raw))
    if not marks:
        return [], "no page delimiters in the sidecar"
    numbers = [int(m.group(1)) for m in marks]
    if numbers != list(range(1, len(marks) + 1)):
        return [], "page delimiters are not 1 to N in order"
    pages = [
        raw[m.end() : marks[i + 1].start() if i + 1 < len(marks) else len(raw)]
        for i, m in enumerate(marks)
    ]
    return [p.strip("\n") for p in pages], None


def _strip_folio(page: str) -> tuple[str, str | None]:
    lines = page.rstrip().split("\n")
    if len(lines) > 1 and _FOLIO.match(lines[-1].strip()):
        return "\n".join(lines[:-1]).rstrip(), lines[-1].strip().lower()
    return page, None


def _flat_labels(folios: list[str | None], first_page: int | None) -> tuple[list[str], str]:
    n = len(folios)
    numeric = {i: int(f) for i, f in enumerate(folios) if f and f.isdigit()}
    if not any(f for f in folios):
        if first_page is not None:
            return [str(first_page + i) for i in range(n)], "record-first-page"
        return [str(i + 1) for i in range(n)], "index-fallback"
    labels: list[str] = []
    inferred = False
    for i, f in enumerate(folios):
        if f:
            labels.append(f)
            continue
        after = next((j for j in range(i + 1, n) if j in numeric), None)
        before = next((j for j in range(i - 1, -1, -1) if j in numeric), None)
        if after is not None:
            labels.append(str(numeric[after] - (after - i)))
        elif before is not None:
            labels.append(str(numeric[before] + (i - before)))
        else:
            labels.append(str(i + 1))
        inferred = True
    return labels, "folio-inferred" if inferred else "folio"


def _load_extracts(path: Path, first_page: int | None) -> tuple[Sidecar | None, str | None]:
    pages, problem = _split_pages(path.read_text(encoding="utf-8"))
    if problem:
        return None, problem
    meta: dict[str, object] = {}
    meta_path = path.with_name("text.meta.json")
    if meta_path.is_file():
        try:
            loaded = json.loads(meta_path.read_text(encoding="utf-8"))
            meta = loaded if isinstance(loaded, dict) else {}
        except (OSError, ValueError):
            return None, "text.meta.json cannot be read"
    declared = meta.get("page_count")
    if isinstance(declared, int) and declared != len(pages):
        return None, f"page count {len(pages)} disagrees with the meta file's {declared}"
    raw_map = meta.get("printed_page_map")
    ocr = bool(meta.get("ocr"))
    if isinstance(raw_map, dict) and all(str(i) in raw_map for i in range(1, len(pages) + 1)):
        labels = [str(raw_map[str(i)]).lower() for i in range(1, len(pages) + 1)]
        return Sidecar("extracts", path, pages, labels, "map", ocr), None
    bodies, folios = zip(*(_strip_folio(p) for p in pages), strict=True)
    labels, how = _flat_labels(list(folios), first_page)
    return Sidecar("extracts", path, list(bodies), labels, how, ocr), None


def _load_flat(path: Path, first_page: int | None) -> tuple[Sidecar | None, str | None]:
    pages, problem = _split_pages(path.read_text(encoding="utf-8"))
    if problem:
        return None, problem
    bodies, folios = zip(*(_strip_folio(p) for p in pages), strict=True)
    labels, how = _flat_labels(list(folios), first_page)
    return Sidecar("flat", path, list(bodies), labels, how, False), None


def find_sidecar(root: Path | None, stem: str, *, first_page: int | None = None) -> SidecarLookup:
    """Look for the sidecar of `stem` in both layouts under `root`; say which answered."""
    tried = ("extracts", "flat")
    if root is None:
        return SidecarLookup(None, None, tried, "no sidecar folder is configured")
    root = Path(root)
    problems: list[str] = []
    for layout, finder, loader in (
        ("extracts", _extracts_path, _load_extracts),
        ("flat", _flat_path, _load_flat),
    ):
        path = finder(root, stem)
        if path is None:
            continue
        sidecar, problem = loader(path, first_page)
        if sidecar is not None:
            return SidecarLookup(sidecar, layout, tried)
        problems.append(f"{layout}: {problem}")
    if problems:
        return SidecarLookup(None, None, tried, "; ".join(problems))
    return SidecarLookup(None, None, tried, "no sidecar in either layout for this source")
