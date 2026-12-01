"""One transcription run over a queued recording, and the queue (docs/spec/transcription.md).

The recording is opened for reading only. Its sound is staged as a 16 kHz mono WAV, the task
`transcribe` is sent through the gateway, the reply is checked (timecodes, speech) and, only
when it passes, the time-coded sidecar is written beside nothing: to `<extracts_root>/<stem>/`.
A file that cannot be transcribed for its own sake (damaged, silent, no speech, a reply that
fails the checks) ends `not_transcribed` with the cause; a cause that is the installation's
(no ffmpeg, no adequate model, the spend cap, a failed backend) leaves it `queued`.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.ingest import queue
from knowledgeharness.ingest.transcribe import check, media
from knowledgeharness.ingest.transcribe.check import Segment
from knowledgeharness.ingest.transcribe.media import Audio
from knowledgeharness.runtime.gateway import (
    BackendError,
    CapReached,
    Gateway,
    LedgerFailed,
    NoBackend,
    NoRoute,
)

TASK = "transcribe"
TRANSCRIBED, NOT_TRANSCRIBED, QUEUED = "transcribed", "not_transcribed", "queued"
SUSPECT = "transcribed_suspect"


@dataclass(frozen=True)
class TranscribeSettings:
    language: str | None = None  # None: the model works the language out
    measure_model: str | None = None  # a named model, whether or not it has a record (calibration)
    tokens_per_second: int = 12  # the reply budget the gateway reserves, per second of sound


@dataclass
class TranscribeOutcome:
    path: Path
    status: str  # transcribed, not_transcribed, queued
    cause: str | None = None
    code: str | None = None
    segments: tuple[Segment, ...] = ()
    seconds: float = 0.0
    words: int = 0
    language: str | None = None
    folder: Path | None = None
    route: str | None = None
    model: str | None = None
    file_status: str | None = None
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def complete(self) -> bool:
        return self.status == TRANSCRIBED


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _write_text(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _segments(parsed: Any) -> tuple[tuple[Segment, ...], str | None]:
    """The segments of a model's reply, or why the reply is not a transcript."""
    if not isinstance(parsed, dict) or not isinstance(parsed.get("segments"), list):
        return (), "the reply has no list of segments"
    out: list[Segment] = []
    try:
        for raw in parsed["segments"]:
            out.append(
                Segment(
                    float(raw["start"]),
                    float(raw["end"]),
                    str(raw["text"]),
                    raw.get("avg_logprob"),
                    raw.get("no_speech_prob"),
                )
            )
    except (KeyError, TypeError, ValueError) as exc:
        return (), f"a segment in the reply is malformed ({type(exc).__name__}: {exc})"
    return tuple(out), None


def _fail(
    path: Path, status: str, code: str, cause: str, *, audio: Audio | None = None
) -> TranscribeOutcome:
    return TranscribeOutcome(
        path, status, cause, code, seconds=audio.seconds if audio else 0.0,
        warnings=audio.warnings if audio else (),
    )  # fmt: skip


def _ask(
    gateway: Gateway, audio: Audio, settings: TranscribeSettings
) -> tuple[Any, str | None, str, str, str, str]:
    """(parsed reply, problem code, cause, route, model) from the gateway."""
    prompt = json.dumps({"audio": str(audio.wav), "language": settings.language})
    budget = max(2000, int(audio.seconds * settings.tokens_per_second))
    try:
        if settings.measure_model:  # a ledgered measurement call, for making a quality record
            res = gateway.call_model(
                settings.measure_model, TASK, prompt, max_output_tokens=budget, expect_json=True
            )
        else:
            res = gateway.call(TASK, prompt, max_output_tokens=budget, expect_json=True)
    except NoRoute as exc:
        return None, "no-route", str(exc), "", "", ""
    except (CapReached, LedgerFailed, NoBackend, BackendError) as exc:
        return None, "model-unavailable", f"{type(exc).__name__}: {exc}", "", "", ""
    if res.parsed is None:
        return (
            None,
            "abstained",
            f"the model gave no usable answer: {res.abstain}",
            res.route,
            res.model,
            "",
        )
    return res.parsed, None, "", res.route, res.model, ""


def transcribe_file(
    path: Path,
    extracts_root: Path,
    *,
    gateway: Gateway,
    settings: TranscribeSettings | None = None,
    staging: Path | None = None,
) -> TranscribeOutcome:
    """Transcribe one recording. Never raises on a bad file."""
    path, settings = Path(path), settings or TranscribeSettings()
    try:
        head = path.open("rb").read(16)
        source_sha = _sha256(path)
    except OSError as exc:
        return _fail(
            path, NOT_TRANSCRIBED, "unreadable", f"the file is not there or cannot be read: {exc}"
        )
    kind = "video" if media.is_video(path, head) else "audio"
    with tempfile.TemporaryDirectory(dir=staging) as td:
        got = media.extract_audio(path, Path(td) / "audio.wav")
        if isinstance(got, media.MediaError):
            status = QUEUED if got.code == "tool-missing" else NOT_TRANSCRIBED
            return _fail(path, status, got.code, got.cause)
        parsed, code, cause, route, model, _ = _ask(gateway, got, settings)
        if code:
            status = NOT_TRANSCRIBED if code == "abstained" else QUEUED
            return _fail(path, status, code, cause, audio=got)
    segments, why = _segments(parsed)
    if why:
        return _fail(path, NOT_TRANSCRIBED, "abstained", why, audio=got)
    problem = check.timecode_problem(segments, got.seconds)
    if problem:
        return _fail(
            path, NOT_TRANSCRIBED, "timecodes", f"timecodes out of order: {problem}", audio=got
        )
    problem = check.speech_problem(segments)
    if problem:
        return _fail(path, NOT_TRANSCRIBED, "no-speech", problem, audio=got)
    dropped = list(parsed.get("dropped") or [])
    status = SUSPECT if (got.warnings or dropped) else TRANSCRIBED
    folder = Path(extracts_root) / path.stem
    folder.mkdir(parents=True, exist_ok=True)
    meta = {
        "transcript": True, "source": path.name, "source_sha256": source_sha, "kind": kind,
        "seconds": round(got.seconds, 3), "language": parsed.get("language"),
        "segments": len(segments), "words": check.word_count(segments),
        "model": parsed.get("model") or {"name": model}, "route": route,
        "warnings": list(got.warnings), "dropped": dropped, "file_status": status,
        "extractor": f"ingest.transcribe ({got.via})",
    }  # fmt: skip
    _write_text(folder / "text.txt", check.sidecar_text(segments))
    _write_text(folder / "text.meta.json", json.dumps(meta, indent=2, sort_keys=True) + "\n")
    return TranscribeOutcome(
        path, TRANSCRIBED, None, None, segments, got.seconds, meta["words"],
        str(meta["language"]) if meta["language"] else None, folder, route, model, status,
        got.warnings,
    )  # fmt: skip


def transcribe_queue(
    data_root: Path,
    extracts_root: Path,
    *,
    gateway: Gateway,
    clock: Clock,
    settings: TranscribeSettings | None = None,
) -> list[TranscribeOutcome]:
    """Run every queued entry of `transcription_queue.json` and write its result back."""
    out: list[TranscribeOutcome] = []
    entries: Sequence[dict[str, Any]] = queue.read_queue(data_root, queue.TRANSCRIPTION)
    for entry in [e for e in entries if e.get("status") == QUEUED]:
        path = Path(str(entry.get("path", "")))
        if not path.is_file():
            res = _fail(path, NOT_TRANSCRIBED, "unreadable", f"the file is not there: {path}")
        elif _sha256(path) != entry.get("sha256"):
            res = _fail(
                path, NOT_TRANSCRIBED, "changed",
                "the file's bytes changed since it was queued: not transcribed",
            )  # fmt: skip
        else:
            res = transcribe_file(path, extracts_root, gateway=gateway, settings=settings)
        queue.update_entry(
            data_root, queue.TRANSCRIPTION, str(entry["sha256"]),
            status=res.status, cause=res.cause, code=res.code, segments=len(res.segments),
            words=res.words, seconds=round(res.seconds, 3), file_status=res.file_status,
            transcribed_at=clock.now().isoformat() if res.status != QUEUED else None,
        )  # fmt: skip
        out.append(res)
    return out
