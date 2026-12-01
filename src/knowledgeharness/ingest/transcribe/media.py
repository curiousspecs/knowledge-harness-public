"""Audio intake: any recording, or a video's sound, to 16 kHz mono 16-bit PCM in a WAV file.

A 16 kHz mono 16-bit WAV is read with the standard library. Everything else (other WAV formats,
MP3, AAC, FLAC, Ogg, Opus, and the audio track of a video) goes through the system `ffmpeg`
binary, called as a separate program: no media library is a dependency, and no ffmpeg code is
linked or copied. Without `ffmpeg` a file that needs it ends "not transcribed" with that cause.

`extract_audio` never raises on a bad file: it returns a `MediaError` whose `cause` says why the
file cannot be transcribed (damaged, no audio track, silent, a tool missing).
"""

from __future__ import annotations

import array
import os
import shutil
import struct
import subprocess
import sys
import wave
from dataclasses import dataclass
from pathlib import Path

from knowledgeharness.ingest.pdfdoc import VIDEO_EXTENSIONS, is_video

RATE = 16000
__all__ = ["VIDEO_EXTENSIONS", "Audio", "MediaError", "extract_audio", "find_ffmpeg", "is_video"]
SILENT_PEAK = 64  # of 32768: a recording whose loudest sample is below this holds no speech
DECODE_SECONDS = 4 * 3600


@dataclass(frozen=True)
class Audio:
    wav: Path  # 16 kHz mono 16-bit PCM
    seconds: float
    via: str  # "wave" or "ffmpeg"
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class MediaError:
    cause: str
    code: str  # unreadable, no-audio, silent, tool-missing


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg") or shutil.which("ffmpeg.exe") or os.environ.get("FFMPEG") or None


def is_silent(pcm: bytes) -> bool:
    """Digital silence or near it: the loudest sample is below SILENT_PEAK."""
    return _peak(pcm) < SILENT_PEAK


def decode_problem(code: int, pcm: bytes, err: str) -> MediaError | None:
    """Why a decode produced nothing usable (a damaged file, a video with no sound), or None."""
    if code == 0 and pcm:
        return None
    line = (err.splitlines() or ["no output"])[-1][:200]
    if "does not contain any stream" in err or "matches no streams" in err:
        return MediaError(f"the file has no audio track ({line})", "no-audio")
    return MediaError(f"the file is damaged or not audio: {line}", "unreadable")


def _peak(pcm: bytes) -> int:
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    return max((abs(s) for s in samples), default=0)


def _write_wav(dest: Path, pcm: bytes) -> None:
    tmp = dest.with_name(dest.name + ".tmp")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    os.replace(tmp, dest)


def _direct(path: Path) -> tuple[bytes | None, str | None]:
    """The samples of a 16 kHz mono 16-bit WAV, or (None, why not)."""
    try:
        with wave.open(str(path)) as w:
            if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, RATE):
                return None, "not 16 kHz mono 16-bit"
            return w.readframes(w.getnframes()), None
    except (wave.Error, EOFError, OSError, struct.error) as exc:
        return None, f"not a readable WAV: {exc}"


def _ffmpeg_decode(ffmpeg: str, path: Path) -> tuple[bytes, str, int]:
    proc = subprocess.run(
        [ffmpeg, "-nostdin", "-hide_banner", "-v", "error", "-i", str(path), "-vn", "-map", "0:a:0",
         "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-t", str(DECODE_SECONDS), "-"],
        capture_output=True, check=False, timeout=3600,
    )  # fmt: skip
    return proc.stdout, proc.stderr.decode("utf-8", "replace").strip(), proc.returncode


def extract_audio(path: Path, dest: Path, *, ffmpeg: str | None = None) -> Audio | MediaError:
    """Write the file's sound to `dest` (a WAV) and say how long it is, or say why it cannot be
    done. The source is opened for reading only."""
    path, dest = Path(path), Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg or find_ffmpeg()
    pcm, why = _direct(path)
    via = "wave"
    warnings: tuple[str, ...] = ()
    if pcm is None:
        if ffmpeg is None:
            return MediaError(
                f"the file needs the ffmpeg program to be read ({why}) and ffmpeg was not found "
                "(PATH, or the FFMPEG variable); install it from the system package manager",
                "tool-missing",
            )
        try:
            pcm, err, code = _ffmpeg_decode(ffmpeg, path)
        except (OSError, subprocess.SubprocessError) as exc:
            return MediaError(f"ffmpeg could not be run: {exc}", "tool-missing")
        via = "ffmpeg"
        problem = decode_problem(code, pcm, err)
        if problem:
            return problem
        if err:
            warnings = (f"the decoder reported: {err.splitlines()[0][:160]}",)
    if len(pcm) < 2 * RATE // 10:
        return MediaError("the file holds less than a tenth of a second of sound", "unreadable")
    if is_silent(pcm):
        return MediaError("the recording is silent: no speech to transcribe", "silent")
    _write_wav(dest, pcm)
    return Audio(dest, len(pcm) / 2 / RATE, via, warnings)
