"""Increment I3: the parts of the local model's backend that need no model: reading the timestamp
tokens, the two drops (a window taken for silence, a repeated loop), the log-mel input, and the
pinned download. The model itself is in test_tr_model.py."""

from __future__ import annotations

import io
import urllib.request
from pathlib import Path
from typing import Any

import pytest

from knowledgeharness.ingest.transcribe import model as tm

TS = 1000  # an id standing for the first timestamp token


def ts(seconds: float) -> int:
    return TS + round(seconds / 0.02)


# -- the timestamp tokens ------------------------------------------------------------------


def test_text_between_a_start_and_an_end_timestamp_is_a_segment() -> None:
    ids = [ts(0.0), 5, 6, ts(2.4), ts(2.4), 7, ts(5.0)]
    pieces, lone = tm.read_tokens(ids, TS)
    assert [(p.start, p.end, p.ids) for p in pieces] == [(0.0, 2.4, [5, 6]), (2.4, 5.0, [7])]
    assert lone is True  # the output ends on one timestamp: nothing after it in the window


def test_output_that_ends_on_a_pair_of_timestamps_is_not_lone() -> None:
    pieces, lone = tm.read_tokens([ts(0.0), 5, ts(3.0), ts(3.0)], TS)
    assert len(pieces) == 1 and lone is False


def test_text_with_no_closing_timestamp_is_left_out() -> None:
    pieces, lone = tm.read_tokens([ts(0.0), 5, ts(1.0), ts(1.0), 6, 7], TS)
    assert [p.ids for p in pieces] == [[5]] and lone is False


def test_no_timestamps_no_segments() -> None:
    assert tm.read_tokens([5, 6, 7], TS) == ([], False)


# -- the drops -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("no_speech", "logprob", "dropped"),
    [(0.9, -1.5, True), (0.9, -0.3, False), (0.1, -1.5, False), (0.6, -1.0, False)],
)
def test_a_window_is_dropped_only_when_it_is_silent_and_unsure(
    no_speech: float, logprob: float, dropped: bool
) -> None:
    assert tm.window_is_silence(no_speech, logprob) is dropped


def test_a_repeated_loop_is_told_from_ordinary_text() -> None:
    assert tm.is_loop("thank you " * 40)
    assert not tm.is_loop("The committee met on the second of October and the treasurer reported.")


# -- the input -----------------------------------------------------------------------------


def test_the_mel_filters_are_80_non_negative_triangles_of_equal_area() -> None:
    np = pytest.importorskip("numpy")
    f = tm.mel_filters(np)
    assert f.shape == (80, 201) and f.min() >= 0.0
    peaks = f.argmax(axis=1)
    assert list(peaks) == sorted(peaks)  # the filters rise in frequency
    widths = (f > 0).sum(axis=1)
    assert widths[0] < widths[-1]  # and widen with it
    area = f.sum(axis=1) * (16000 / 400)
    assert area.max() / area.min() < 8  # Slaney scaling keeps the areas of one order


def test_the_log_mel_of_silence_is_constant_and_has_the_frames_of_the_audio() -> None:
    np = pytest.importorskip("numpy")
    f = tm.mel_filters(np)
    mel = tm.log_mel(np, np.zeros(16000 * 5, dtype="float32"), f)
    assert mel.shape == (80, 5 * 100 + 3000)
    assert float(mel.max() - mel.min()) < 1e-6
    tone = np.sin(2 * np.pi * 440 * np.arange(16000 * 2) / 16000).astype("float32") * 0.5
    loud = tm.log_mel(np, tone, f)
    assert loud[:, :150].max() > loud[:, 400:].max()  # energy where the tone is, none after


# -- the pinned model ----------------------------------------------------------------------


def test_a_model_folder_without_the_weights_or_with_other_weights_is_refused(
    tmp_path: Path,
) -> None:
    assert "is not there" in (tm.model_problem(tmp_path) or "")
    (tmp_path / "model.bin").write_bytes(b"not the pinned weights")
    assert "not the pinned file" in (tm.model_problem(tmp_path) or "")


def test_a_download_whose_hash_differs_from_the_pin_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Fake(io.BytesIO):
        def __enter__(self) -> Fake:
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

    asked: list[str] = []

    def fake_open(url: str, timeout: float = 0) -> Fake:
        asked.append(url)
        return Fake(b"some other bytes")

    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    with pytest.raises(ValueError, match="not the pinned"):
        tm.fetch_model(tmp_path / "m")
    assert all(
        u.startswith("https://huggingface.co/Systran/faster-whisper-tiny/resolve/") for u in asked
    )
    assert all(tm.DEFAULT_MODEL.revision in u for u in asked)  # a pinned revision, never "main"


def test_the_pinned_model_is_the_small_mit_one() -> None:
    m = tm.DEFAULT_MODEL
    assert (
        m.licence == "mit"
        and m.parameters_m <= 80
        and len(m.sha256) == 64
        and len(m.revision) == 40
    )
    assert m.details()["file_sha256"] == m.sha256 and m.version.endswith(m.revision[:12])
