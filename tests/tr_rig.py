"""Test rig for transcription (increment I3). Nothing here touches an account or the network.

Two kinds of model reach the transcription code in tests:

- `Responder`: a scripted backend behind the gateway's stub route. It answers from a function of
  the request it is given, so the checks, the sidecar, the queue and the hand-back are tested
  without a model and run everywhere;
- the real model (`Systran/faster-whisper-tiny` through `WhisperBackend`), found in the model
  cache; the tests that need it carry `needs_model` and are skipped, with the reason stated,
  where the libraries or the model are missing. `needs_ffmpeg` is the same for the system
  `ffmpeg` program.

`word_errors` is the scorer: only test code reads a fixture's truth files.
"""

from __future__ import annotations

import json
import re
import shutil
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from helpers import make_profile

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest.transcribe import model as tmodel
from knowledgeharness.ingest.transcribe.media import find_ffmpeg
from knowledgeharness.runtime.gateway import Completion, Gateway
from knowledgeharness.runtime.profile import GatewaySettings, InstallationProfile, ModelSpec
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import read_data

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "fixtures"
INPUT = FIXTURES_ROOT / "transcribe-01" / "input"
MINUTES, NOTICE, REMINDER, DAMAGED = (
    "reading_room_minutes.wav",
    "map_cabinet_notice.mp4",
    "stocktake_reminder.wav",
    "damaged_recording.wav",
)

needs_ffmpeg = pytest.mark.skipif(
    find_ffmpeg() is None,
    reason=(
        "the ffmpeg program was not found (PATH, or the FFMPEG variable); install it from the "
        "system package manager to run the tests that read video, other audio formats and "
        "damaged files (the tests on 16 kHz WAV files run without it)"
    ),
)


def _model_skip_reason() -> str | None:
    why = tmodel.runtime_problem()
    if why:
        return why
    return tmodel.model_problem(tmodel.model_dir())


_WHY = _model_skip_reason()
needs_model = pytest.mark.skipif(
    _WHY is not None,
    reason=(
        f"not run: model unavailable ({_WHY}). The model is downloaded from huggingface.co "
        "(`kh ingest transcribe --fetch-model`) into the model cache (KH_MODEL_CACHE or "
        ".cache/models); `uv sync --group transcribe` installs the libraries"
    ),
)


def tone_wav(path: Path, seconds: float = 1.0, *, rate: int = 16000, channels: int = 1) -> Path:
    """A loud 16-bit WAV (a square wave): not silent, not speech. A stub model is asked about it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = (b"\x00\x40" * 20 + b"\x00\xc0" * 20) * channels
    body = frame * int(rate * seconds / 40)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(body)
    return path


def silent_wav(path: Path, seconds: float = 1.0) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * int(16000 * seconds))
    return path


def seg(start: float, end: float, text: str, **kw: Any) -> dict[str, Any]:
    return {
        "start": start,
        "end": end,
        "text": text,
        "avg_logprob": -0.3,
        "no_speech_prob": 0.01,
        **kw,
    }


def reply(segments: list[dict[str, Any]], *, duration: float = 1.0, **kw: Any) -> str:
    return json.dumps(
        {"language": "en", "duration": duration, "segments": segments, "dropped": [], **kw}
    )


@dataclass
class Responder:
    """The stand-in model: `answer(request) -> reply text`. Logs every request it is given."""

    answer: Callable[[dict[str, Any]], str]
    seen: list[dict[str, Any]] = field(default_factory=list)
    audio_existed: list[bool] = field(default_factory=list)

    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion:
        body = json.loads(prompt)
        self.seen.append(body)
        self.audio_existed.append(Path(body["audio"]).is_file())
        return Completion(self.answer(body), 1, 10, 0.0, "stub-transcriber-1")


@dataclass
class Rig:
    profile: InstallationProfile
    clock: FixedClock
    quality: QualityRecords
    gateway: Gateway
    backend: Responder

    def ledger(self) -> list[dict[str, Any]]:
        return read_data(self.profile.path("spend.jsonl"))


def make_rig(
    tmp_path: Path,
    clock: FixedClock,
    answer: Callable[[dict[str, Any]], str],
    *,
    stub: bool = True,
    local: tuple[str, Any] | None = None,
) -> Rig:
    """A gateway whose stub route (or one local model) is the scripted backend."""
    models = (ModelSpec(name=local[0], route="local", size=0.039),) if local else ()
    profile = make_profile(tmp_path / "gw", gateway=GatewaySettings(models=models, stub=stub))
    quality = QualityRecords(profile, clock)
    backend = Responder(answer)
    backends: dict[str, Any] = {"stub": backend}
    if local:
        backends[local[0]] = local[1]
    run_id = RunLog(profile, clock).start(trigger="manual", command=("test",))
    gateway = Gateway(
        profile, quality=quality, backends=backends, clock=clock, run_id=run_id,
        cap_tokens=1_000_000,
    )  # fmt: skip
    return Rig(profile, clock, quality, gateway, backend)


def copy_fixture(name: str, folder: Path, as_name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (as_name or name)
    shutil.copyfile(INPUT / name, dest)
    return dest


# -- the scorer (reads truth; test code only) ------------------------------------------------


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]+", " ", text.lower().replace("-", " ")).split()


def word_errors(reference: str, hypothesis: str) -> tuple[int, int, int, int]:
    """(substitutions, deletions, insertions, reference words) by edit distance on words."""
    ref, hyp = words(reference), words(hypothesis)
    d = [[(0, 0, 0)] * (len(hyp) + 1) for _ in range(len(ref) + 1)]
    for i in range(1, len(ref) + 1):
        d[i][0] = (0, i, 0)
    for j in range(1, len(hyp) + 1):
        d[0][j] = (0, 0, j)
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hyp) + 1):
            if ref[i - 1] == hyp[j - 1]:
                d[i][j] = d[i - 1][j - 1]
                continue
            s, de, ins = d[i - 1][j - 1], d[i - 1][j], d[i][j - 1]
            best = min(
                ((sum(s) + 1, (s[0] + 1, s[1], s[2])), (sum(de) + 1, (de[0], de[1] + 1, de[2])),
                 (sum(ins) + 1, (ins[0], ins[1], ins[2] + 1))),
                key=lambda c: c[0],
            )  # fmt: skip
            d[i][j] = best[1]
    sub, dele, ins = d[len(ref)][len(hyp)]
    return sub, dele, ins, len(ref)
