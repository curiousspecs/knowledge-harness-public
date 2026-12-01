"""Increment I3 exit tests on the real model: a small Whisper-family model run on the CPU through
the gateway. Skipped, with the reason stated, where the transcription libraries or the model are
not installed ("not run: model unavailable"); the logic is tested on the stub in test_tr_run.py.
Truth files are read here, by the scorer, and nowhere in the code under test."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from in_rig import make_world
from tr_rig import (
    DAMAGED,
    FIXTURES_ROOT,
    INPUT,
    MINUTES,
    NOTICE,
    REMINDER,
    make_rig,
    needs_ffmpeg,
    needs_model,
    word_errors,
    words,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit
from knowledgeharness.ingest.transcribe import check, transcribe_file, transcribe_queue
from knowledgeharness.ingest.transcribe import model as tmodel
from knowledgeharness.ingest.transcribe.calibrate import measure, record_quality
from knowledgeharness.ingest.transcript_handback import hand_back_transcripts
from knowledgeharness.runtime.gateway import Gateway

TRUTH = FIXTURES_ROOT / "transcribe-01" / "truth"
WER_CEILING = 0.25  # ASSUMED ceiling for the tiny model on clean synthetic speech


def truth() -> dict:  # type: ignore[type-arg]
    return json.loads((TRUTH / "TRUTH.json").read_text(encoding="utf-8"))


def script(name: str) -> str:
    return (TRUTH / name).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def backend() -> object:
    return tmodel.WhisperBackend(tmodel.model_dir())


def real_rig(tmp_path: Path, clock: FixedClock, backend: object) -> tuple[object, Gateway]:
    rig = make_rig(
        tmp_path, clock, lambda _r: "", stub=False, local=(tmodel.DEFAULT_MODEL.name, backend)
    )
    results = measure(
        rig.gateway, tmodel.DEFAULT_MODEL.name,
        [
            (INPUT / MINUTES, script("script-minutes.txt")),
            (INPUT / REMINDER, script("script-reminder.txt")),
        ],
        work=tmp_path,
    )  # fmt: skip
    record_quality(rig.quality, results)
    return rig, rig.gateway


@needs_model
def test_exit_word_error_rate_on_the_fixture_audio_with_the_count_shown(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    _rig, gw = real_rig(tmp_path, clock, backend)
    out = transcribe_file(INPUT / MINUTES, tmp_path / "ex", gateway=gw)
    assert out.status == "transcribed", out.cause
    text = " ".join(s.text for s in out.segments)
    sub, dele, ins, n = word_errors(script("script-minutes.txt"), text)
    wer = (sub + dele + ins) / n
    print(f"WER {wer:.3f}: {sub} substitutions, {dele} deletions, {ins} insertions over {n} words")
    assert n == len(words(script("script-minutes.txt"))) and wer <= WER_CEILING, (sub, dele, ins, n)
    product = check.word_error_rate(script("script-minutes.txt"), text)
    assert (product.substitutions, product.deletions, product.insertions) == (sub, dele, ins)
    assert out.route == "local" and out.model == tmodel.DEFAULT_MODEL.name


@needs_model
def test_exit_timecodes_are_monotonic_and_each_passage_is_found_where_it_was_planted(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    _rig, gw = real_rig(tmp_path, clock, backend)
    out = transcribe_file(INPUT / MINUTES, tmp_path / "ex", gateway=gw)
    assert out.status == "transcribed", out.cause
    starts = [s.start for s in out.segments]
    ends = [s.end for s in out.segments]
    assert starts == sorted(starts) and ends == sorted(ends) and len(starts) >= 3
    assert check.timecode_problem(out.segments, out.seconds) is None
    sidecar = check.read_sidecar(
        (tmp_path / "ex" / "reading_room_minutes" / "text.txt").read_text(encoding="utf-8")
    )
    for planted in truth()["files"][MINUTES]["passages"]:
        found = check.spot_check(sidecar, planted["text"])
        assert found.found and found.start is not None and found.end is not None, planted["voice"]
        assert abs(found.start - planted["start_s"]) <= 2.0, (planted["voice"], found.start)
        gap = truth()["gap_seconds"]
        assert planted["end_s"] - 1.0 <= found.end <= planted["end_s"] + gap + 1.0, (
            planted["voice"],
            found.end,
        )
        print(
            f"{planted['voice']}: planted {planted['start_s']}-{planted['end_s']} s, "
            f"found {found.start}-{found.end} s, "
            f"{found.result.hits}/{found.result.reference_words} words"
        )


@needs_model
@needs_ffmpeg
def test_the_audio_of_a_video_is_transcribed(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    _rig, gw = real_rig(tmp_path, clock, backend)
    out = transcribe_file(INPUT / NOTICE, tmp_path / "ex", gateway=gw)
    assert out.status == "transcribed", out.cause
    meta = json.loads(
        (tmp_path / "ex" / "map_cabinet_notice" / "text.meta.json").read_text(encoding="utf-8")
    )
    assert meta["kind"] == "video" and meta["model"]["name"] == tmodel.DEFAULT_MODEL.name
    text = " ".join(s.text for s in out.segments)
    sub, dele, ins, n = word_errors(script("script-notice.txt"), text)
    print(f"video WER {(sub + dele + ins) / n:.3f}: {sub} sub, {dele} del, {ins} ins over {n}")
    assert (sub + dele + ins) / n <= WER_CEILING


@needs_model
def test_exit_a_corrupt_file_ends_not_transcribed_with_the_cause_and_the_model_is_never_called(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    rig, gw = real_rig(tmp_path, clock, backend)
    before = len([r for r in rig.ledger() if r["kind"] == "spend"])  # type: ignore[attr-defined]
    dep = tmp_path / "dep"
    dep.mkdir()
    shutil.copyfile(INPUT / DAMAGED, dep / DAMAGED)
    out = transcribe_file(dep / DAMAGED, tmp_path / "ex", gateway=gw)
    assert out.status in ("not_transcribed", "queued") and out.cause
    if out.status == "not_transcribed":
        assert "damaged" in out.cause
    assert len([r for r in rig.ledger() if r["kind"] == "spend"]) == before  # type: ignore[attr-defined]
    assert not (tmp_path / "ex").exists()


@needs_model
def test_the_quality_record_names_the_model_revision_licence_and_file_hash(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    rig, _ = real_rig(tmp_path, clock, backend)
    rec = rig.quality.latest("transcribe", tmodel.DEFAULT_MODEL.name)  # type: ignore[attr-defined]
    assert (
        rec is not None
        and rec["of"]
        == len(words(script("script-minutes.txt"))) + len(words(script("script-reminder.txt")))
        and rec["details"] == tmodel.DEFAULT_MODEL.details()
    )
    d = rec["details"]
    assert d["licence"] == "mit" and len(d["revision"]) == 40 and len(d["file_sha256"]) == 64
    print(f"quality record: {rec['caught']}/{rec['of']} words against {rec['threshold']}: {d}")
    assert rec["caught"] / rec["of"] >= rec["threshold"], rec  # the local route is open to it


@needs_model
def test_a_model_below_its_bar_is_not_routed_to(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    rig = make_rig(
        tmp_path, clock, lambda _r: "", stub=False, local=(tmodel.DEFAULT_MODEL.name, backend)
    )
    rig.quality.record("transcribe", tmodel.DEFAULT_MODEL.name, caught=50, of=100, threshold=0.8)
    out = transcribe_file(INPUT / REMINDER, tmp_path / "ex", gateway=rig.gateway)
    assert (
        out.status == "queued"
        and out.code == "no-route"
        and "below the threshold" in (out.cause or "")
    )


@needs_model
def test_the_deposit_clip_goes_from_the_deposit_to_the_shelf_with_its_sidecar(
    tmp_path: Path, clock: FixedClock, backend: object
) -> None:
    world = make_world(tmp_path, clock)
    ingest_deposit(world.deposit, world.env)
    _rig, gw = real_rig(tmp_path / "gw", clock, backend)
    outs = transcribe_queue(world.data, world.data / "extracts", gateway=gw, clock=clock)
    assert [o.path.name for o in outs] == ["clip-0007.wav"] and outs[0].status == "transcribed", (
        outs[0].cause
    )
    (item,) = hand_back_transcripts(world.env, world.data / "extracts")
    assert item.disposition == "INGESTED" and item.record_key in world.fake.items
    side = world.tree / "_extracts" / "clip-0007" / "text.txt"
    reference = (FIXTURES_ROOT / "deposit-01" / "truth" / "audio-script.txt").read_text(
        encoding="utf-8"
    )
    sub, dele, ins, n = word_errors(
        reference, " ".join(s.text for s in check.read_sidecar(side.read_text(encoding="utf-8")))
    )
    print(
        f"deposit clip WER {(sub + dele + ins) / n:.3f}: {sub} sub, {dele} del, {ins} ins over {n}"
    )
    assert (sub + dele + ins) / n <= WER_CEILING
