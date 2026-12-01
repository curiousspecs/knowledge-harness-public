"""A run over one file or over the queue: resume by page, the time budget, never in place, the
sidecar written whole (docs/spec/ocr.md).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium

from knowledgeharness.clock import Clock
from knowledgeharness.ingest import queue
from knowledgeharness.ingest.extract import delimiter_problem, sidecar_text
from knowledgeharness.ingest.ocr import quality
from knowledgeharness.ingest.ocr.engine import OcrEngine
from knowledgeharness.ingest.ocr.page import OcrSettings, read_page, render_dpi  # noqa: F401

SETTINGS_VERSION = "ocr-2"  # bumped when a change to the page logic should void saved parts
PARTS = "ocr_parts"


class InPlaceError(RuntimeError):
    """The output folder is the source's own folder, or inside it."""


class SourceError(RuntimeError):
    """The file cannot be opened as a PDF."""


@dataclass
class OcrOutcome:
    pdf: Path
    status: str  # ocr_complete, ocr_suspect, queued (stopped), ocr_failed
    pages: int = 0
    pages_done: int = 0
    reused: int = 0
    verdicts: dict[str, int] = field(default_factory=dict)
    sidecar: Path | None = None
    stopped: bool = False
    error: str | None = None

    @property
    def complete(self) -> bool:
        return self.sidecar is not None


def in_place_problem(pdf: Path, extracts_root: Path) -> str | None:
    source_dir = pdf.resolve().parent
    out = extracts_root.resolve()
    if out == source_dir or source_dir in out.parents:
        return f"the output folder {extracts_root} is the source's own folder or inside it"
    return None


def budget_spent(elapsed: float, budget: float | None) -> bool:
    return budget is not None and elapsed >= budget


def renderer_version() -> str:
    return str(pdfium.version.PYPDFIUM_INFO.version)


def part_key(sha256: str, settings: OcrSettings, engine_name: str) -> str:
    raw = json.dumps(
        [SETTINGS_VERSION, sha256, settings.lang, settings.dpi, engine_name, renderer_version()]
    )
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


def _atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _part_path(parts: Path, number: int) -> Path:
    return parts / f"p{number:06d}.json"


def reusable_part(parts: Path, number: int, key: str) -> dict[str, Any] | None:
    """The committed part for a page if it was made under this run's key; otherwise None."""
    try:
        loaded = json.loads(_part_path(parts, number).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (
        isinstance(loaded, dict)
        and loaded.get("run_key") == key
        and loaded.get("page") == number
        and isinstance(loaded.get("text"), str)
        and isinstance(loaded.get("note"), dict)
    ):
        return loaded
    return None


def _write_part(parts: Path, number: int, key: str, text: str, note: dict[str, Any]) -> None:
    body = {"run_key": key, "page": number, "text": text, "note": note}
    _atomic(_part_path(parts, number), json.dumps(body, ensure_ascii=False, sort_keys=True))


def _finished(folder: Path, key: str, pdf: Path, pages: int) -> OcrOutcome | None:
    """A sidecar already written under this key: nothing to do."""
    try:
        meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not (folder / "text.txt").is_file() or meta.get("run_key") != key:
        return None
    if meta.get("page_count") != pages:
        return None
    return OcrOutcome(
        pdf, str(meta.get("file_status")), pages, pages, pages, dict(meta.get("verdicts", {})),
        folder / "text.txt",
    )  # fmt: skip


def _run_file(
    pdf: Path,
    extracts_root: Path,
    engine: OcrEngine,
    settings: OcrSettings,
    stop: Callable[[], bool],
) -> OcrOutcome:
    pdf, extracts_root = Path(pdf), Path(extracts_root)
    problem = in_place_problem(pdf, extracts_root)
    if problem:
        raise InPlaceError(problem)
    try:
        data = pdf.read_bytes()
        doc = pdfium.PdfDocument(data)
    except (OSError, RuntimeError, ValueError) as exc:  # PdfiumError is a RuntimeError
        if "password" in str(exc).lower():
            raise SourceError(f"{pdf.name} is encrypted") from exc
        raise SourceError(f"{pdf.name} cannot be opened: {exc}") from exc
    sha = hashlib.sha256(data).hexdigest()
    key = part_key(sha, settings, engine.name)
    folder = extracts_root / pdf.stem
    parts = folder / PARTS
    total = len(doc)
    done = _finished(folder, key, pdf, total)
    if done is not None:
        return done
    texts: dict[int, str] = {}
    notes: dict[int, dict[str, Any]] = {}
    reused = 0
    stopped = False
    for number in range(1, total + 1):
        part = reusable_part(parts, number, key)
        if part is not None:
            texts[number], notes[number] = part["text"], part["note"]
            reused += 1
            continue
        if stop():
            stopped = True
            break
        result = read_page(doc[number - 1], number, engine, settings)
        note = result.note.as_dict()
        _write_part(parts, number, key, result.text, note)
        texts[number], notes[number] = result.text, note
    verdicts = Counter(n["verdict"] for n in notes.values())
    outcome = OcrOutcome(
        pdf, "queued", total, len(texts), reused, dict(sorted(verdicts.items())), None, stopped
    )
    if len(texts) < total:
        return outcome
    ordered = [texts[n] for n in range(1, total + 1)]
    text = sidecar_text(ordered)
    problem = delimiter_problem(text, total)
    if problem:
        raise RuntimeError(f"the sidecar would be wrong: {problem}")
    status = quality.file_status([notes[n]["verdict"] for n in range(1, total + 1)])
    meta = {
        "page_count": total,
        "ocr": True,
        "source": pdf.name,
        "source_sha256": sha,
        "extractor": f"{engine.name} with pypdfium2 {renderer_version()}",
        "lang": settings.lang,
        "dpi": settings.dpi,
        "run_key": key,
        "file_status": status,
        "verdicts": dict(sorted(verdicts.items())),
        "page_notes": [notes[n] for n in range(1, total + 1)],
    }
    _atomic(
        folder / "text.meta.json",
        json.dumps(meta, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )
    _atomic(folder / "text.txt", text)
    shutil.rmtree(parts, ignore_errors=True)
    outcome.status, outcome.sidecar = status, folder / "text.txt"
    return outcome


def _stopper(timer: Callable[[], float], budget: float | None) -> Callable[[], bool]:
    if budget is None:
        return lambda: False
    start = timer()
    return lambda: budget_spent(timer() - start, budget)


def _preflight(engine: OcrEngine, lang: str) -> None:
    check = getattr(engine, "preflight", None)
    if check is not None:
        check(lang)


def ocr_file(
    pdf: Path,
    extracts_root: Path,
    *,
    engine: OcrEngine,
    settings: OcrSettings = OcrSettings(),  # noqa: B008
    timer: Callable[[], float] = time.monotonic,
) -> OcrOutcome:
    """Read the image-only pages of `pdf` into `<extracts_root>/<stem>/text.txt`. The source is
    opened for reading only. Stops cleanly when the budget is spent; a later call resumes."""
    _preflight(engine, settings.lang)
    return _run_file(pdf, extracts_root, engine, settings, _stopper(timer, settings.budget_seconds))


def ocr_queue(
    data_root: Path,
    extracts_root: Path,
    *,
    engine: OcrEngine,
    clock: Clock,
    settings: OcrSettings = OcrSettings(),  # noqa: B008
    timer: Callable[[], float] = time.monotonic,
) -> list[OcrOutcome]:
    """Run every `queued` entry of the OCR queue and write each entry's new status back. The
    budget covers the whole call."""
    pending = [e for e in queue.read_queue(data_root, queue.OCR) if e.get("status") == "queued"]
    if not pending:
        return []
    _preflight(engine, settings.lang)
    stop = _stopper(timer, settings.budget_seconds)
    outcomes: list[OcrOutcome] = []
    out_of_time = False
    for entry in pending:
        path = Path(str(entry.get("path", "")))
        if out_of_time:
            break
        try:
            outcome = _run_file(path, extracts_root, engine, settings, stop)
        except (SourceError, OSError) as exc:
            outcome = OcrOutcome(path, "ocr_failed", error=str(exc))
        outcomes.append(outcome)
        out_of_time = outcome.stopped
        fields: dict[str, Any] = {
            "status": outcome.status, "pages": outcome.pages, "pages_done": outcome.pages_done,
            "verdicts": outcome.verdicts,
        }  # fmt: skip
        if outcome.error:
            fields["error"] = outcome.error
        if outcome.complete:
            fields["ocr_done_at"] = clock.now().isoformat()
        queue.update_entry(data_root, queue.OCR, str(entry["sha256"]), **fields)
    return outcomes
