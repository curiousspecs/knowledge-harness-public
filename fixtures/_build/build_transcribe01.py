"""Build fixtures/transcribe-01: spoken recordings for local transcription (increment I3).

Speech is synthesised from the scripts below with the flite voices of a system ffmpeg built with
libflite (flite is under a permissive licence); nothing third-party is recorded. The scripts are
written here and are invented. Writes `transcribe-01/input` (two WAV files, one MP4, one damaged
WAV) and `transcribe-01/truth` (the scripts, the planted offsets, TRUTH.json).

Needs: ffmpeg with libflite and the aac encoder, on PATH. Standard library otherwise.
Run: python fixtures/_build/build_transcribe01.py
"""

from __future__ import annotations

import json
import random
import struct
import subprocess
import tempfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "transcribe-01"
INP, TRU = ROOT / "input", ROOT / "truth"

RATE = 16000
GAP_SECONDS = 2.5

# (voice, text): one passage per voice, a pause between passages
MINUTES = [
    (
        "kal",
        "The reading room opened at nine on the first of March. The librarian counted forty four "
        "visitors before noon. A donation of thirty bound volumes arrived from the harbour board, "
        "and each was entered in the accession ledger.",
    ),
    (
        "slt",
        "In the afternoon the committee voted to extend the loan period from two weeks to three. "
        "The motion carried by seven votes to two. The secretary will write to every member "
        "before the end of the month.",
    ),
    (
        "awb",
        "Please return all overdue volumes to the front desk by Friday. The reading room will "
        "close early on the twenty first of March for the annual stocktake.",
    ),
]
NOTICE = [
    (
        "rms",
        "Notice to readers. The map cabinet is moved to the upper landing. Please ask at the "
        "desk for the key, and return it before the room closes.",
    ),
]
F_MINUTES, F_NOTICE, F_DAMAGED = (
    "reading_room_minutes.wav",
    "map_cabinet_notice.mp4",
    "damaged_recording.wav",
)
F_CHEAP = "stocktake_reminder.wav"
REMINDER = [("kal", "The annual stocktake begins on the twenty first of March.")]


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


def _speak(voice: str, text: str, out: Path) -> float:
    with tempfile.TemporaryDirectory() as td:
        txt = Path(td) / "t.txt"
        txt.write_text(text, encoding="utf-8")
        _ffmpeg(
            "-f", "lavfi", "-i", f"flite=textfile={txt}:voice={voice}",
            "-ar", str(RATE), "-ac", "1", "-map_metadata", "-1",
            "-fflags", "+bitexact", "-flags:a", "+bitexact", str(out),
        )  # fmt: skip
    with wave.open(str(out)) as w:
        return w.getnframes() / w.getframerate()


def _pcm(path: Path) -> bytes:
    with wave.open(str(path)) as w:
        return w.readframes(w.getnframes())


def _join(passages: list[tuple[str, str]], dest: Path) -> list[dict[str, object]]:
    """One WAV from the passages with GAP_SECONDS of digital silence between them; the planted
    start and end of each passage, in seconds, are returned."""
    planted: list[dict[str, object]] = []
    body = bytearray()
    silence = b"\x00\x00" * int(RATE * GAP_SECONDS)
    with tempfile.TemporaryDirectory() as td:
        for i, (voice, text) in enumerate(passages):
            part = Path(td) / f"p{i}.wav"
            _speak(voice, text, part)
            data = _pcm(part)
            if i:
                body += silence
            start = len(body) / 2 / RATE
            body += data
            planted.append(
                {
                    "voice": voice,
                    "text": text,
                    "start_s": round(start, 3),
                    "end_s": round(len(body) / 2 / RATE, 3),
                }
            )
    with wave.open(str(dest), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(bytes(body))
    return planted


def _video(wav: Path, dest: Path) -> None:
    with wave.open(str(wav)) as w:
        seconds = w.getnframes() / w.getframerate()
    _ffmpeg(
        "-f", "lavfi", "-i", f"testsrc2=size=160x120:rate=10:duration={seconds:.2f}",
        "-i", str(wav), "-c:v", "mpeg4", "-q:v", "8", "-c:a", "aac", "-b:a", "48k",
        "-shortest", "-map_metadata", "-1", "-fflags", "+bitexact", "-flags:v", "+bitexact",
        "-flags:a", "+bitexact", str(dest),
    )  # fmt: skip


def _damaged(dest: Path) -> None:
    """A file that says it is a WAV and is not: the RIFF header is there, the format chunk is
    damaged and what follows is seeded noise, not samples."""
    rng = random.Random(20261130)
    noise = bytes(rng.randrange(256) for _ in range(48000))
    header = b"RIFF" + struct.pack("<I", 48100) + b"WAVE" + b"fmt " + struct.pack("<I", 9999)
    dest.write_bytes(header + noise)


def main() -> None:
    INP.mkdir(parents=True, exist_ok=True)
    TRU.mkdir(parents=True, exist_ok=True)
    minutes = _join(MINUTES, INP / F_MINUTES)
    notice_wav = INP.parent / "_notice.wav"
    notice = _join(NOTICE, notice_wav)
    _video(notice_wav, INP / F_NOTICE)
    notice_wav.unlink()
    reminder = _join(REMINDER, INP / F_CHEAP)
    _damaged(INP / F_DAMAGED)
    (TRU / "script-minutes.txt").write_text(
        "\n".join(str(p["text"]) for p in minutes) + "\n", encoding="utf-8", newline="\n"
    )
    (TRU / "script-notice.txt").write_text(
        str(notice[0]["text"]) + "\n", encoding="utf-8", newline="\n"
    )
    (TRU / "script-reminder.txt").write_text(
        str(reminder[0]["text"]) + "\n", encoding="utf-8", newline="\n"
    )
    truth = {
        "fixture": "transcribe-01",
        "gap_seconds": GAP_SECONDS,
        "files": {
            F_MINUTES: {"script": "script-minutes.txt", "passages": minutes, "kind": "audio"},
            F_NOTICE: {
                "script": "script-notice.txt",
                "passages": notice,
                "kind": "video",
                "note": "the picture is a colour test pattern; the speech is in the audio track",
            },
            F_CHEAP: {"script": "script-reminder.txt", "passages": reminder, "kind": "audio"},
            F_DAMAGED: {"kind": "corrupt", "expect": "not transcribed, with the cause"},
        },
    }
    (TRU / "TRUTH.json").write_text(
        json.dumps(truth, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    main()
