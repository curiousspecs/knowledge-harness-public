"""Increment I3: one transcription run and the queue, on the gateway's stub route (a scripted
backend), so the checks, the sidecar and the queue are tested without a model and run
everywhere. The real model's run is in test_tr_model.py. No test reads a truth file."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from tr_rig import (
    DAMAGED,
    INPUT,
    REMINDER,
    copy_fixture,
    make_rig,
    needs_ffmpeg,
    reply,
    seg,
    silent_wav,
    tone_wav,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import queue
from knowledgeharness.ingest.transcribe import (
    TranscribeSettings,
    check,
    transcribe_file,
    transcribe_queue,
)

TWO = [seg(0.0, 1.5, "The committee met."), seg(1.5, 3.0, "It was agreed to buy a lamp.")]


def good(_req: dict[str, Any]) -> str:
    return reply(TWO, duration=3.0)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_a_run_writes_the_time_coded_sidecar_and_names_the_model(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    src = tone_wav(tmp_path / "dep" / "meeting.wav", 3.0)
    out = transcribe_file(src, tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "transcribed" and out.cause is None, out.cause
    folder = tmp_path / "ex" / "meeting"
    assert out.folder == folder
    lines = (folder / "text.txt").read_text(encoding="utf-8").splitlines()
    assert lines == [
        "[00:00:00.000 --> 00:00:01.500] The committee met.",
        "[00:00:01.500 --> 00:00:03.000] It was agreed to buy a lamp.",
    ]
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    assert meta["transcript"] is True and meta["source"] == "meeting.wav"
    assert meta["source_sha256"] == sha(src) and meta["kind"] == "audio"
    assert meta["segments"] == 2 and meta["words"] == 10
    assert meta["seconds"] == pytest.approx(3.0, abs=0.01) and meta["language"] == "en"
    assert meta["file_status"] == "transcribed" and meta["route"] == "stub"
    assert sorted(p.name for p in folder.iterdir()) == ["text.meta.json", "text.txt"]


def test_the_model_is_asked_through_the_gateway_and_the_call_is_ledgered(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    (req,) = rig.backend.seen
    assert req["language"] is None and rig.backend.audio_existed == [True]
    assert not Path(req["audio"]).exists()  # the staged audio is removed when the run ends
    (row,) = [r for r in rig.ledger() if r["kind"] == "spend"]
    assert row["task_type"] == "transcribe" and row["route"] == "stub" and row["outcome"] == "ok"


def test_the_language_is_passed_on(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, good)
    transcribe_file(
        tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway,
        settings=TranscribeSettings(language="de"),
    )  # fmt: skip
    assert rig.backend.seen[0]["language"] == "de"


def test_the_source_is_never_written_and_nothing_lands_beside_it(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    src = tone_wav(tmp_path / "dep" / "a.wav", 3.0)
    before = src.read_bytes()
    transcribe_file(src, tmp_path / "ex", gateway=rig.gateway)
    assert src.read_bytes() == before and [p.name for p in src.parent.iterdir()] == ["a.wav"]


def test_a_second_run_on_the_same_bytes_writes_the_same_sidecar(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    src = tone_wav(tmp_path / "a.wav", 3.0)
    transcribe_file(src, tmp_path / "ex1", gateway=rig.gateway)
    transcribe_file(src, tmp_path / "ex2", gateway=rig.gateway)
    for name in ("text.txt", "text.meta.json"):
        assert (tmp_path / "ex1/a" / name).read_bytes() == (tmp_path / "ex2/a" / name).read_bytes()


# -- the corrupt, the silent, the unusable -------------------------------------------------


@needs_ffmpeg
def test_the_corrupt_fixture_ends_not_transcribed_with_the_cause_and_no_sidecar(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    out = transcribe_file(
        copy_fixture(DAMAGED, tmp_path / "dep"), tmp_path / "ex", gateway=rig.gateway
    )
    assert out.status == "not_transcribed" and out.code == "unreadable"
    assert out.cause is not None and "damaged" in out.cause
    assert not (tmp_path / "ex").exists() or not any((tmp_path / "ex").rglob("*"))
    assert rig.backend.seen == []  # no model call was made for it
    assert not [r for r in rig.ledger() if r["kind"] == "spend"]


def test_a_silent_recording_is_not_sent_to_the_model(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, good)
    out = transcribe_file(silent_wav(tmp_path / "q.wav", 2.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "not_transcribed" and out.code == "silent" and rig.backend.seen == []


def test_timecodes_out_of_order_are_not_used(tmp_path: Path, clock: FixedClock) -> None:
    bad = [seg(0.0, 2.0, "one"), seg(5.0, 6.0, "two"), seg(3.0, 4.0, "three")]
    rig = make_rig(tmp_path, clock, lambda _r: reply(bad, duration=10.0))
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 10.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "not_transcribed" and out.code == "timecodes"
    assert out.cause is not None and "segment 3 starts" in out.cause
    assert not (tmp_path / "ex" / "a").exists()


def test_a_segment_past_the_end_of_the_recording_is_not_used(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, lambda _r: reply([seg(0.0, 40.0, "long")], duration=3.0))
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "not_transcribed" and out.code == "timecodes"


def test_a_reply_with_no_words_is_no_speech(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, lambda _r: reply([seg(0.0, 1.0, " ")], duration=3.0))
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert (
        out.status == "not_transcribed"
        and out.code == "no-speech"
        and out.cause == "no speech recognised"
    )


def test_a_reply_that_is_not_json_is_an_abstention_not_a_transcript(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, lambda _r: "I heard some talking.")
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "not_transcribed" and out.code == "abstained"
    assert out.cause is not None and "malformed JSON" in out.cause


def test_a_reply_missing_its_segments_is_not_a_transcript(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, lambda _r: json.dumps({"language": "en"}))
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert (
        out.status == "not_transcribed"
        and out.code == "abstained"
        and "segments" in (out.cause or "")
    )


def test_a_dropped_window_or_decoder_warning_makes_the_file_suspect(
    tmp_path: Path, clock: FixedClock
) -> None:
    dropped = [{"at": 30.0, "why": "window taken for silence"}]
    rig = make_rig(tmp_path, clock, lambda _r: reply(TWO, duration=3.0, dropped=dropped))
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    meta = json.loads((tmp_path / "ex/a/text.meta.json").read_text(encoding="utf-8"))
    assert out.status == "transcribed" and meta["file_status"] == "transcribed_suspect"
    assert meta["dropped"] == dropped


# -- no route is not the file's fault ---------------------------------------------------------


def test_with_no_adequate_model_the_file_stays_queued_and_the_refusal_is_ledgered(
    tmp_path: Path, clock: FixedClock
) -> None:
    from tr_rig import Responder

    rig = make_rig(tmp_path, clock, good, stub=False, local=("tiny-test", Responder(good)))
    # no stub route and no quality record for the task on the local model (KH-43)
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "queued" and out.code == "no-route"
    assert out.cause is not None and "transcribe" in out.cause and "no quality record" in out.cause
    assert rig.backend.seen == [] and not (tmp_path / "ex").exists()
    assert [r["kind"] for r in rig.ledger()] == ["route_refused"]


def test_a_local_model_with_an_adequate_record_is_routed_to(
    tmp_path: Path, clock: FixedClock
) -> None:
    from tr_rig import Responder

    local = Responder(good)
    rig = make_rig(tmp_path, clock, good, stub=False, local=("tiny-test", local))
    rig.quality.record("transcribe", "tiny-test", caught=90, of=100, threshold=0.8)
    out = transcribe_file(tone_wav(tmp_path / "a.wav", 3.0), tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "transcribed" and out.route == "local" and len(local.seen) == 1


# -- the queue -------------------------------------------------------------------------------


def _queue(tmp_path: Path, clock: FixedClock, *files: Path) -> Path:
    data = tmp_path / "data"
    for f in files:
        queue.add_entry(
            data,
            queue.TRANSCRIPTION,
            {"file": f.name, "sha256": sha(f), "path": str(f)},
            clock=clock,
        )
    return data


def test_the_queue_is_read_and_each_entry_gets_its_status_back(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    ok = tone_wav(tmp_path / "dep" / "a.wav", 3.0)
    quiet = silent_wav(tmp_path / "dep" / "b.wav", 2.0)
    data = _queue(tmp_path, clock, ok, quiet)
    outs = transcribe_queue(data, tmp_path / "ex", gateway=rig.gateway, clock=clock)
    assert [o.status for o in outs] == ["transcribed", "not_transcribed"]
    a, b = queue.read_queue(data, queue.TRANSCRIPTION)
    assert a["status"] == "transcribed" and a["segments"] == 2 and a["words"] == 10
    assert a["seconds"] == pytest.approx(3.0, abs=0.01) and a["cause"] is None
    assert b["status"] == "not_transcribed" and "silent" in b["cause"] and b["code"] == "silent"


def test_a_finished_entry_is_not_read_again(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, good)
    data = _queue(tmp_path, clock, tone_wav(tmp_path / "dep" / "a.wav", 3.0))
    transcribe_queue(data, tmp_path / "ex", gateway=rig.gateway, clock=clock)
    assert transcribe_queue(data, tmp_path / "ex", gateway=rig.gateway, clock=clock) == []
    assert len(rig.backend.seen) == 1


def test_an_entry_whose_file_changed_since_it_was_queued_is_not_transcribed(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, good)
    f = tone_wav(tmp_path / "dep" / "a.wav", 3.0)
    data = _queue(tmp_path, clock, f)
    tone_wav(f, 4.0)  # the bytes change
    (out,) = transcribe_queue(data, tmp_path / "ex", gateway=rig.gateway, clock=clock)
    assert (
        out.status == "not_transcribed"
        and "changed" in (out.cause or "")
        and rig.backend.seen == []
    )


def test_an_entry_whose_file_is_gone_is_not_transcribed(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, good)
    f = tone_wav(tmp_path / "dep" / "a.wav", 3.0)
    data = _queue(tmp_path, clock, f)
    f.unlink()
    (out,) = transcribe_queue(data, tmp_path / "ex", gateway=rig.gateway, clock=clock)
    assert out.status == "not_transcribed" and "not there" in (out.cause or "")


def test_the_fixture_clip_goes_through_the_stub_like_any_recording(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(
        tmp_path, clock, lambda _r: reply([seg(0.0, 3.5, "stub words here")], duration=3.5)
    )
    out = transcribe_file(INPUT / REMINDER, tmp_path / "ex", gateway=rig.gateway)
    assert out.status == "transcribed" and check.word_count(out.segments) == 3
