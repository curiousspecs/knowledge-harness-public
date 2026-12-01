"""Local transcription of recordings into time-coded sidecars (docs/spec/transcription.md,
KH-62, KH-49, increment I3)."""

from knowledgeharness.ingest.transcribe.check import (
    Segment,
    SpotCheck,
    WordErrors,
    spot_check,
    word_error_rate,
)
from knowledgeharness.ingest.transcribe.run import (
    TranscribeOutcome,
    TranscribeSettings,
    transcribe_file,
    transcribe_queue,
)

__all__ = [
    "Segment",
    "SpotCheck",
    "TranscribeOutcome",
    "TranscribeSettings",
    "WordErrors",
    "spot_check",
    "transcribe_file",
    "transcribe_queue",
    "word_error_rate",
]
