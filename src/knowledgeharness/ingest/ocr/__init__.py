"""Local OCR for image-only PDFs (docs/spec/ocr.md, KH-62, increment I2)."""

from knowledgeharness.ingest.ocr.engine import (
    EngineError,
    OcrEngine,
    Recognition,
    TesseractEngine,
    Word,
)
from knowledgeharness.ingest.ocr.page import OcrSettings, PageNote, PageResult, read_page
from knowledgeharness.ingest.ocr.run import (
    InPlaceError,
    OcrOutcome,
    SourceError,
    ocr_file,
    ocr_queue,
)

__all__ = [
    "EngineError",
    "InPlaceError",
    "OcrEngine",
    "OcrOutcome",
    "OcrSettings",
    "PageNote",
    "PageResult",
    "Recognition",
    "SourceError",
    "TesseractEngine",
    "Word",
    "ocr_file",
    "ocr_queue",
    "read_page",
]
