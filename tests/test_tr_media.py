"""Increment I3: audio intake. A 16 kHz mono WAV is read without any program; everything else
(video, other formats, damaged files) needs the system ffmpeg and is skipped, with the reason
stated, where it is missing. Inputs are the fixture's input files and files made here."""

from __future__ import annotations

import subprocess
import wave
from pathlib import Path

import pytest
from tr_rig import DAMAGED, INPUT, MINUTES, NOTICE, REMINDER, needs_ffmpeg, silent_wav, tone_wav

from knowledgeharness.ingest.transcribe import media
from knowledgeharness.ingest.transcribe.media import Audio, MediaError


def test_a_16k_mono_wav_is_read_without_ffmpeg(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(media, "find_ffmpeg", lambda: None)
    got = media.extract_audio(INPUT / REMINDER, tmp_path / "a.wav")
    assert isinstance(got, Audio) and got.via == "wave"
    with wave.open(str(INPUT / REMINDER)) as w:
        assert got.seconds == pytest.approx(w.getnframes() / 16000)
    assert (tmp_path / "a.wav").is_file()


def test_another_wav_format_without_ffmpeg_says_the_tool_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(media, "find_ffmpeg", lambda: None)
    stereo = tone_wav(tmp_path / "s.wav", rate=44100, channels=2)
    got = media.extract_audio(stereo, tmp_path / "a.wav")
    assert isinstance(got, MediaError) and got.code == "tool-missing" and "ffmpeg" in got.cause


def test_a_silent_recording_is_not_transcribable(tmp_path: Path) -> None:
    got = media.extract_audio(silent_wav(tmp_path / "q.wav", 2.0), tmp_path / "a.wav")
    assert isinstance(got, MediaError) and got.code == "silent" and "silent" in got.cause
    assert not (tmp_path / "a.wav").exists()


def test_the_source_is_never_changed(tmp_path: Path) -> None:
    src = tone_wav(tmp_path / "t.wav")
    before = src.read_bytes()
    media.extract_audio(src, tmp_path / "out" / "a.wav")
    assert src.read_bytes() == before and sorted(p.name for p in tmp_path.iterdir()) == [
        "out",
        "t.wav",
    ]


def test_video_by_extension_and_signature() -> None:
    assert media.is_video(Path("x.mp4"), b"")
    assert media.is_video(Path("x.bin"), b"\x00\x00\x00\x18ftypmp42")
    assert not media.is_video(Path("x.m4a"), b"\x00\x00\x00\x18ftypM4A ")
    assert not media.is_video(Path("x.wav"), b"RIFF\x00\x00\x00\x00WAVE")


@needs_ffmpeg
def test_the_corrupt_fixture_is_damaged_and_the_cause_is_the_decoders(tmp_path: Path) -> None:
    got = media.extract_audio(INPUT / DAMAGED, tmp_path / "a.wav")
    assert isinstance(got, MediaError) and got.code == "unreadable"
    assert "damaged" in got.cause and len(got.cause) > 25
    assert not (tmp_path / "a.wav").exists()


@needs_ffmpeg
def test_the_audio_of_a_video_is_extracted(tmp_path: Path) -> None:
    got = media.extract_audio(INPUT / NOTICE, tmp_path / "a.wav")
    assert isinstance(got, Audio) and got.via == "ffmpeg"
    assert 7.0 < got.seconds < 12.0, got.seconds
    with wave.open(str(got.wav)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)


@needs_ffmpeg
def test_a_long_stereo_wav_is_converted(tmp_path: Path) -> None:
    got = media.extract_audio(INPUT / MINUTES, tmp_path / "m.wav")  # already 16 kHz mono
    assert isinstance(got, Audio) and got.seconds == pytest.approx(36.463 + 0.0, abs=0.01)
    stereo = tone_wav(tmp_path / "s.wav", 2.0, rate=44100, channels=2)
    conv = media.extract_audio(stereo, tmp_path / "c.wav")
    assert (
        isinstance(conv, Audio)
        and conv.via == "ffmpeg"
        and conv.seconds == pytest.approx(2.0, abs=0.05)
    )


@needs_ffmpeg
def test_a_video_with_no_audio_track_says_so(tmp_path: Path) -> None:
    mute = tmp_path / "mute.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "testsrc2=size=64x64:rate=5:duration=1", "-c:v", "mpeg4", str(mute)],
        check=True,
    )  # fmt: skip
    got = media.extract_audio(mute, tmp_path / "a.wav")
    assert isinstance(got, MediaError) and got.code == "no-audio" and "no audio track" in got.cause


@needs_ffmpeg
def test_a_truncated_recording_is_read_as_far_as_it_goes_and_the_loss_is_reported(
    tmp_path: Path,
) -> None:
    whole = (INPUT / NOTICE).read_bytes()
    cut = tmp_path / "cut.mp4"
    cut.write_bytes(whole[: len(whole) // 2])
    got = media.extract_audio(cut, tmp_path / "a.wav")
    # a file cut short either ends "damaged" or comes back shorter with the decoder's warning
    assert isinstance(got, MediaError) or (got.seconds < 9.5 and got.warnings)
