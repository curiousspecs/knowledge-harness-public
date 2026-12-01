"""Measuring a transcription model against passages whose words are known, and writing the
gateway's quality record for the task `transcribe` (KH-43, D33).

The caller supplies the cases (a recording and the text that was read aloud); nothing here
opens a fixture's truth files. Caught is the reference words matched, of is the reference
words; the model's name, revision, licence and file hash go in the record's details.
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.ingest.transcribe import check
from knowledgeharness.ingest.transcribe.model import DEFAULT_MODEL, TASK, TranscriptionModel
from knowledgeharness.ingest.transcribe.run import TranscribeSettings, transcribe_file
from knowledgeharness.runtime.gateway import Gateway
from knowledgeharness.runtime.quality import QualityRecords

ADEQUATE = (
    0.80  # words matched over words read aloud; ASSUMED bar for a transcript used as a source
)


@dataclass(frozen=True)
class CaseResult:
    file: str
    errors: check.WordErrors | None  # None: the file was not transcribed
    cause: str | None = None


def measure(
    gateway: Gateway, model: str, cases: Sequence[tuple[Path, str]], *, work: Path | None = None
) -> list[CaseResult]:
    """Transcribe each recording with the named model and count its word errors."""
    out: list[CaseResult] = []
    with tempfile.TemporaryDirectory(dir=work) as td:
        for audio, reference in cases:
            run = transcribe_file(
                audio, Path(td) / "extracts", gateway=gateway,
                settings=TranscribeSettings(measure_model=model),
            )  # fmt: skip
            if not run.complete:
                out.append(CaseResult(audio.name, None, run.cause))
                continue
            text = " ".join(s.text for s in run.segments)
            out.append(CaseResult(audio.name, check.word_error_rate(reference, text)))
    return out


def record_quality(
    quality: QualityRecords,
    results: Sequence[CaseResult],
    *,
    info: TranscriptionModel = DEFAULT_MODEL,
    threshold: float = ADEQUATE,
) -> tuple[int, int]:
    """Write the record: (words matched, words read aloud) over every case. A case that could
    not be transcribed counts all its words as missed, so it counts only if its text is known."""
    caught = sum(r.errors.hits for r in results if r.errors)
    of = sum(r.errors.reference_words for r in results if r.errors)
    quality.record(
        TASK, info.name, caught=caught, of=of, threshold=threshold, version=info.version,
        details=info.details(),
    )  # fmt: skip
    return caught, of
