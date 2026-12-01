"""The local transcription model and its gateway backend (D33: small local models first; D7: no
hosted model is called; the gateway opens no connection, `fetch_model` is the one download).

The model is a Whisper-family speech model converted for CTranslate2 and run on the CPU through
`ctranslate2` (MIT). The log-mel input and the reading of the timestamp tokens are written here
from the published description of the model's input and output. Weights are not in the
repository: `fetch_model` downloads a pinned revision into the model cache and refuses a file
whose hash differs. The runtime libraries (ctranslate2, numpy, tokenizers) are the optional
`transcribe` dependency group; this module imports them only when a model is loaded.

The backend speaks the gateway's text interface: its prompt is a JSON object naming a 16 kHz mono
WAV and a language (or null to detect it), its reply is JSON with the segments, each with its
start and end in seconds. Tokens reported to the ledger are windows read (in) and tokens
decoded (out).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import urllib.request
import wave
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from knowledgeharness.runtime.gateway import Completion

TASK = "transcribe"
WINDOW_SECONDS = 30
RATE = 16000
HOP = 160
N_FFT = 400
N_MELS = 80
FRAMES = WINDOW_SECONDS * RATE // HOP  # 3000
TIME_STEP = 0.02
NO_SPEECH_ABOVE, LOGPROB_BELOW = 0.6, -1.0  # a window that is both is taken for silence
COMPRESSION_ABOVE = 2.4  # a segment that compresses this well is a repeated loop


@dataclass(frozen=True)
class TranscriptionModel:
    name: str
    revision: str
    licence: str
    file: str
    sha256: str
    parameters_m: int
    extra_files: tuple[str, ...] = ("config.json", "tokenizer.json", "vocabulary.txt")

    def details(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "revision": self.revision,
            "licence": self.licence,
            "file": self.file,
            "file_sha256": self.sha256,
            "parameters_millions": self.parameters_m,
        }

    @property
    def size_billions(self) -> float:
        return self.parameters_m / 1000

    @property
    def version(self) -> str:
        return f"{self.name}@{self.revision[:12]}"


DEFAULT_MODEL = TranscriptionModel(
    name="Systran/faster-whisper-tiny",
    revision="d90ca5fe260221311c53c58e660288d3deb8d356",
    licence="mit",
    file="model.bin",
    sha256="dcb76c6586fc06cbdac6dd21f14cfd129cc4cdd9dce19bf4ffa62e59cbe6e6d1",
    parameters_m=39,
)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def cache_root() -> Path:
    """The repository's model cache: `KH_MODEL_CACHE`, else `.cache/models` under the working
    folder. Nothing in it is committed."""
    return Path(os.environ.get("KH_MODEL_CACHE") or Path.cwd() / ".cache" / "models")


def model_dir(info: TranscriptionModel = DEFAULT_MODEL, cache: Path | None = None) -> Path:
    return (cache or cache_root()) / info.name.replace("/", "--")


def model_problem(dest: Path, info: TranscriptionModel = DEFAULT_MODEL) -> str | None:
    """Why the model in `dest` cannot be used, or None."""
    weights = dest / info.file
    if not weights.is_file():
        return f"the model file {weights} is not there"
    if file_sha256(weights) != info.sha256:
        return f"{weights} is not the pinned file {info.sha256}"
    missing = [f for f in info.extra_files if not (dest / f).is_file()]
    return f"missing model files: {', '.join(missing)}" if missing else None


def runtime_problem() -> str | None:
    try:
        import ctranslate2  # noqa: F401
        import numpy  # noqa: F401
        import tokenizers  # noqa: F401
    except ImportError as exc:
        return (
            f"the transcription libraries are not installed ({exc}); `uv sync --group transcribe`"
        )
    return None


def fetch_model(dest: Path, info: TranscriptionModel = DEFAULT_MODEL) -> Path:
    """Download the pinned revision from huggingface.co into `dest`; the weight file's hash must
    match."""
    dest.mkdir(parents=True, exist_ok=True)
    for rel in (*info.extra_files, info.file):
        target = dest / rel
        if rel == info.file and target.exists() and file_sha256(target) == info.sha256:
            continue
        url = f"https://huggingface.co/{info.name}/resolve/{info.revision}/{rel}"
        tmp = target.with_name(target.name + ".part")
        with urllib.request.urlopen(url, timeout=600) as resp, open(tmp, "wb") as out:
            while block := resp.read(1 << 20):
                out.write(block)
        os.replace(tmp, target)
    got = file_sha256(dest / info.file)
    if got != info.sha256:
        raise ValueError(f"{info.file}: hash {got} is not the pinned {info.sha256}")
    return dest


# -- input: log-mel ---------------------------------------------------------------------


def mel_filters(np: Any) -> Any:
    """80 triangular filters on the Slaney mel scale, 0 to 8000 Hz, each scaled to equal area."""
    f_sp, min_log_hz = 200.0 / 3, 1000.0
    min_log_mel, logstep = min_log_hz / f_sp, math.log(6.4) / 27.0

    def to_mel(hz: Any) -> Any:
        hz = np.asarray(hz, dtype="float64")
        return np.where(
            hz >= min_log_hz,
            min_log_mel + np.log(np.maximum(hz, 1e-9) / min_log_hz) / logstep,
            hz / f_sp,
        )

    def to_hz(mel: Any) -> Any:
        mel = np.asarray(mel, dtype="float64")
        return np.where(
            mel >= min_log_mel, min_log_hz * np.exp(logstep * (mel - min_log_mel)), mel * f_sp
        )

    points = to_hz(np.linspace(to_mel(0.0), to_mel(RATE / 2), N_MELS + 2))
    freqs = np.linspace(0, RATE / 2, N_FFT // 2 + 1)
    diff = np.diff(points)
    ramps = points[:, None] - freqs[None, :]
    lower = -ramps[:-2] / diff[:-1, None]
    upper = ramps[2:] / diff[1:, None]
    weights = np.maximum(0.0, np.minimum(lower, upper))
    weights *= (2.0 / (points[2 : N_MELS + 2] - points[:N_MELS]))[:, None]
    return weights.astype("float32")


def log_mel(np: Any, samples: Any, filters: Any) -> Any:
    """(80, frames) log-mel of the samples, padded with one window of silence at the end."""
    audio = np.concatenate([samples, np.zeros(WINDOW_SECONDS * RATE, dtype="float32")])
    padded = np.pad(audio, N_FFT // 2, mode="reflect")
    window = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)).astype("float32")
    total = (len(padded) - N_FFT) // HOP + 1
    out = np.empty((N_MELS, total - 1), dtype="float32")  # the last frame is dropped
    block = 1500
    for first in range(0, total - 1, block):
        last = min(first + block, total - 1)
        idx = (np.arange(first, last) * HOP)[:, None] + np.arange(N_FFT)[None, :]
        spectrum = np.fft.rfft(padded[idx] * window, axis=1)
        power = (spectrum.real**2 + spectrum.imag**2).astype("float32")
        out[:, first:last] = filters @ power.T
    out = np.log10(np.maximum(out, 1e-10))
    out = np.maximum(out, out.max() - 8.0)
    return ((out + 4.0) / 4.0).astype("float32")


# -- output: the timestamp tokens ------------------------------------------------------------


@dataclass
class Piece:
    start: float
    end: float
    ids: list[int]


def read_tokens(ids: list[int], ts_begin: int) -> tuple[list[Piece], bool]:
    """Pieces of text between a start and an end timestamp; whether the output ends on a lone
    timestamp (the window holds nothing after it). Text with no closing timestamp is left out."""
    pieces: list[Piece] = []
    start: float | None = None
    text: list[int] = []
    for tok in ids:
        if tok >= ts_begin:
            t = (tok - ts_begin) * TIME_STEP
            if text and start is not None:
                pieces.append(Piece(start, t, text))
                text, start = [], None
            else:
                start = t
        else:
            text.append(tok)
    lone = len(ids) >= 2 and ids[-1] >= ts_begin > ids[-2]
    return pieces, lone


def compression_ratio(text: str) -> float:
    raw = text.encode("utf-8")
    return len(raw) / max(len(zlib.compress(raw)), 1)


def window_is_silence(no_speech_prob: float, avg_logprob: float) -> bool:
    """A window the model scores both as likely silence and as low confidence is dropped."""
    return no_speech_prob > NO_SPEECH_ABOVE and avg_logprob < LOGPROB_BELOW


def is_loop(text: str) -> bool:
    """A segment that compresses better than 2.4 is the model repeating itself."""
    return compression_ratio(text) > COMPRESSION_ABOVE


class WhisperBackend:
    """The gateway's local backend for the `transcribe` task."""

    def __init__(
        self,
        model_path: Path,
        info: TranscriptionModel = DEFAULT_MODEL,
        *,
        threads: int | None = None,
        beam_size: int = 5,
    ) -> None:
        import ctranslate2
        import numpy as np
        from tokenizers import Tokenizer

        problem = model_problem(model_path, info)
        if problem:
            raise ValueError(problem)
        self.info, self.beam_size = info, beam_size
        self._np, self._ct = np, ctranslate2
        self._model = ctranslate2.models.Whisper(
            str(model_path), device="cpu", compute_type="int8", inter_threads=1,
            intra_threads=threads or min(os.cpu_count() or 1, 8),
        )  # fmt: skip
        self._tok = Tokenizer.from_file(str(model_path / "tokenizer.json"))
        self._filters = mel_filters(np)
        self._sot, self._eot = self._id("<|startoftranscript|>"), self._id("<|endoftext|>")
        self._task = self._id("<|transcribe|>")
        self._ts_begin = self._id("<|notimestamps|>") + 1

    def _id(self, token: str) -> int:
        found = self._tok.token_to_id(token)
        if found is None:
            raise ValueError(f"the tokenizer has no token {token}")
        return int(found)

    def _language(self, features: Any, wanted: str | None) -> str:
        if wanted:
            return f"<|{wanted}|>"
        (guess,) = self._model.detect_language(features)
        return str(guess[0][0])

    def _read(self, wav: Path) -> Any:
        with wave.open(str(wav)) as w:
            pcm = w.readframes(w.getnframes())
        return self._np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768.0

    def transcribe(self, wav: Path, language: str | None = None) -> dict[str, Any]:
        np = self._np
        samples = self._read(wav)
        duration = len(samples) / RATE
        mel = log_mel(np, samples, self._filters)
        segments: list[dict[str, Any]] = []
        dropped: list[dict[str, Any]] = []
        windows = tokens_out = 0
        lang = ""
        seek = 0.0
        while seek < duration - 0.1:
            first = int(seek * RATE / HOP)  # the mel is padded with a window of silence
            chunk = mel[:, first : first + FRAMES]
            feats = self._ct.StorageView.from_array(np.ascontiguousarray(chunk[None]))
            if not lang:
                lang = self._language(feats, language)
            prompt = [self._sot, self._id(lang), self._task]
            (res,) = self._model.generate(
                feats, [prompt], beam_size=self.beam_size, max_length=448, return_scores=True,
                return_no_speech_prob=True, suppress_blank=True, suppress_tokens=[-1],
                max_initial_timestamp_index=50,
            )  # fmt: skip
            windows += 1
            ids = [i for i in res.sequences_ids[0] if i != self._eot]
            tokens_out += len(ids)
            logprob = float(res.scores[0]) if res.scores else 0.0
            if window_is_silence(float(res.no_speech_prob), logprob):
                dropped.append({"at": round(seek, 2), "why": "window taken for silence"})
                seek += WINDOW_SECONDS
                continue
            pieces, lone = read_tokens(ids, self._ts_begin)
            step: float = WINDOW_SECONDS
            if pieces and not lone:
                step = max(pieces[-1].end, TIME_STEP)  # the text after it is read again
            for p in pieces:
                text = self._tok.decode([i for i in p.ids if i < self._ts_begin]).strip()
                start, end = seek + p.start, min(seek + p.end, duration)
                if not text or start >= duration:
                    continue
                if is_loop(text):
                    dropped.append({"at": round(start, 2), "why": "a repeated loop", "text": text})
                    continue
                segments.append(
                    {
                        "start": round(start, 3), "end": round(max(end, start), 3), "text": text,
                        "avg_logprob": round(logprob, 4),
                        "no_speech_prob": round(float(res.no_speech_prob), 4),
                    }
                )  # fmt: skip
            seek += step
        return {
            "language": lang.strip("<|>"), "duration": round(duration, 3), "segments": segments,
            "dropped": dropped, "windows": windows, "tokens_out": tokens_out,
            "model": self.info.details(),
        }  # fmt: skip

    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion:
        body = json.loads(prompt)
        result = self.transcribe(Path(body["audio"]), body.get("language"))
        text = json.dumps(result, ensure_ascii=False)
        return Completion(
            text, int(result["windows"]), int(result["tokens_out"]), 0.0, self.info.version
        )
