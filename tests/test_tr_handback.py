"""Increment I3: a transcribed recording goes back to ingestion and continues through its
remaining gates (shelving, catalogue, receipt, report), as a finished OCR file does; a recording
that could not be transcribed is held with its cause. The reference manager is the recording
stand-in; with no write key every write is planned and recorded as not sent. The scripted
backend stands in for the model. No test reads a truth file."""

from __future__ import annotations

import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from in_rig import World, make_world
from tr_rig import DAMAGED, INPUT, NOTICE, REMINDER, Rig, make_rig, needs_ffmpeg, reply, seg

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit, records
from knowledgeharness.ingest.report import build_report
from knowledgeharness.ingest.transcribe import transcribe_queue
from knowledgeharness.ingest.transcript_handback import hand_back_transcripts
from knowledgeharness.runtime.stores import read_data

pytestmark = pytest.mark.usefixtures("no_network")

TWO = [
    seg(0.0, 1.5, "The annual stocktake begins."),
    seg(1.5, 3.4, "On the twenty first of March."),
]


def talk(_req: object) -> str:
    return reply(TWO, duration=3.5)


def work(world: World) -> Path:
    """Where transcription writes its sidecars before ingestion shelves them."""
    return world.data / "extracts"


def build(tmp_path: Path, clock: FixedClock, *names: str, **kw: object) -> tuple[World, Rig]:
    deposit = tmp_path / "dep"
    deposit.mkdir()
    for n in names:
        shutil.copyfile(INPUT / n, deposit / n)
    world = make_world(tmp_path, clock, deposit=deposit, **kw)  # type: ignore[arg-type]
    ingest_deposit(world.deposit, world.env)
    return world, make_rig(tmp_path, clock, talk)


def read_queue(world: World, rig: Rig) -> None:
    transcribe_queue(world.data, work(world), gateway=rig.gateway, clock=world.clock)


def test_a_deposited_recording_is_queued_for_transcription_with_nothing_shelved(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, _ = build(tmp_path, clock, REMINDER, NOTICE)
    queued = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    assert [e["file"] for e in queued] == [NOTICE, REMINDER] and {e["status"] for e in queued} == {
        "queued"
    }
    rows = {r["file"]: r for r in records.rows(world.data, "ingest_item")}
    assert rows[NOTICE]["disposition"] == rows[REMINDER]["disposition"] == "QUEUED-TRANSCRIPTION"
    claim = records.rows(world.data, "ingest_claim")[0]
    assert {f["file"]: f["kind"] for f in claim["files"]} == {NOTICE: "video", REMINDER: "audio"}
    assert not list(world.tree.rglob("*.wav")) and not list(world.tree.rglob("*.mp4"))


def test_a_transcribed_recording_continues_through_every_remaining_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "INGESTED", (item.disposition, item.reasons, item.unsure)
    assert item.identity is not None and item.identity.verdict == "UNVERIFIABLE"
    assert item.shelved_path is not None and item.shelved_path.is_file()
    assert item.shelved_path.parent.name == "unsorted" and item.shelved_path.name == REMINDER
    assert item.record_key and item.record_key in world.fake.items
    data = world.fake.items[item.record_key]["data"]
    assert data["itemType"] == "audioRecording" and data["title"] == "stocktake reminder"
    assert data["runningTime"] == "0:00:03" and "transcribed locally" in data["extra"]
    assert item.gates["receipt"] == "ok" and item.receipt is not None and not item.receipt.problems
    folder = world.tree / "_extracts" / item.shelved_path.stem  # the shelf, not the work area
    assert sorted(p.name for p in folder.iterdir()) == [
        f"{item.shelved_path.stem}.md",
        "text.meta.json",
        "text.txt",
    ]
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    assert meta["transcript"] is True and meta["segments"] == 2
    assert "[00:00:01.500 --> 00:00:03.400]" in (folder / f"{item.shelved_path.stem}.md").read_text(
        encoding="utf-8"
    )
    assert any("machine transcript" in n for n in item.notes)
    (entry,) = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    assert entry["handed_back_at"] and entry["record_key"] == item.record_key
    rows = [r for r in records.rows(world.data, "ingest_item") if r.get("from_transcription")]
    assert len(rows) == 1 and rows[0]["disposition"] == "INGESTED"


def test_a_video_is_catalogued_as_a_video_recording(tmp_path: Path, clock: FixedClock) -> None:
    world, rig = build(tmp_path, clock, NOTICE)
    (entry,) = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    sidecar = work(world) / "map_cabinet_notice"
    sidecar.mkdir(parents=True)
    # the extraction of a video's sound needs ffmpeg and is tested in test_tr_media.py: here the
    # sidecar a finished run leaves is written directly, so this test runs everywhere
    from knowledgeharness.ingest.transcribe import check

    segs = tuple(check.Segment(s["start"], s["end"], s["text"]) for s in TWO)
    (sidecar / "text.txt").write_text(check.sidecar_text(segs), encoding="utf-8")
    meta = {
        "transcript": True, "source": NOTICE, "source_sha256": entry["sha256"], "kind": "video",
        "seconds": 9.2, "language": "en", "segments": 2, "words": 10,
        "model": {"name": "stub"}, "route": "stub", "warnings": [], "dropped": [],
        "file_status": "transcribed",
    }  # fmt: skip
    (sidecar / "text.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    from knowledgeharness.ingest import queue

    queue.update_entry(world.data, queue.TRANSCRIPTION, entry["sha256"], status="transcribed")
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "INGESTED", (item.reasons, item.unsure)
    assert world.fake.items[item.record_key]["data"]["itemType"] == "videoRecording"  # type: ignore[index]
    assert rig is not None


def test_the_report_lists_the_recording_as_ingested_and_no_longer_as_queued(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    until = clock.now().replace(year=2030)
    since = clock.now().replace(year=2020)
    before = build_report(world.data, since=since, until=until).text
    assert REMINDER in before.split("## Queued")[1].split("##")[0]
    read_queue(world, rig)
    hand_back_transcripts(world.env, work(world))
    text = build_report(world.data, since=since, until=until).text
    assert REMINDER not in text.split("## Queued")[1].split("##")[0]
    assert REMINDER in text.split("## Ingested")[1]


def test_a_file_still_waiting_for_transcription_is_not_picked_up_and_nothing_is_written(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, _ = build(tmp_path, clock, REMINDER)
    writes = len(world.fake.writes())
    assert hand_back_transcripts(world.env, work(world)) == []
    assert len(world.fake.writes()) == writes and not list(world.tree.rglob("*.wav"))


def test_a_file_is_handed_back_once(tmp_path: Path, clock: FixedClock) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    assert len(hand_back_transcripts(world.env, work(world))) == 1
    writes = len(world.fake.writes())
    assert hand_back_transcripts(world.env, work(world)) == []
    assert len(world.fake.writes()) == writes


@needs_ffmpeg
def test_a_recording_that_could_not_be_transcribed_is_held_with_its_cause(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, DAMAGED)
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION" and "damaged" in item.reasons[0]
    assert item.shelved_path is None and item.record_key is None
    assert not world.fake.writes() and not list(world.tree.rglob("*.wav"))
    text = build_report(
        world.data, since=clock.now().replace(year=2020), until=clock.now().replace(year=2030)
    ).text
    assert DAMAGED in text.split("## Needs a look")[1].split("##")[0]
    assert DAMAGED not in text.split("## Queued")[1].split("##")[0]


def test_a_sidecar_made_from_other_bytes_is_held_not_shelved(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    path = work(world) / "stocktake_reminder" / "text.meta.json"
    meta = json.loads(path.read_text(encoding="utf-8"))
    meta["source_sha256"] = "0" * 64
    path.write_text(json.dumps(meta), encoding="utf-8")
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION" and "bytes" in item.reasons[0]
    assert item.shelved_path is None and not list(world.tree.rglob("*.wav"))


def test_a_sidecar_with_timecodes_out_of_order_is_held(tmp_path: Path, clock: FixedClock) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    text = work(world) / "stocktake_reminder" / "text.txt"
    text.write_text(
        "[00:00:02.000 --> 00:00:03.000] later\n[00:00:00.000 --> 00:00:01.000] earlier\n",
        encoding="utf-8",
    )
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION" and "segment 2 starts" in item.reasons[0]


def test_a_sidecar_that_is_not_time_coded_is_held(tmp_path: Path, clock: FixedClock) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    (work(world) / "stocktake_reminder" / "text.txt").write_text("just words\n", encoding="utf-8")
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION" and "time-coded" in item.reasons[0]


def test_a_sidecar_that_is_missing_is_held(tmp_path: Path, clock: FixedClock) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    shutil.rmtree(work(world) / "stocktake_reminder")
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION" and "cannot be read" in item.reasons[0]


def test_bytes_ingested_before_are_a_duplicate_and_are_not_queued_again(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    (first,) = hand_back_transcripts(world.env, work(world))
    assert first.disposition == "INGESTED"
    again = tmp_path / "dep2"
    again.mkdir()
    shutil.copyfile(INPUT / REMINDER, again / "stocktake_reminder_copy.wav")
    second = ingest_deposit(again, world.env)
    (dup,) = second.items.values()
    assert dup.disposition == "DUPLICATE-EXACT" and first.shelved_path is not None
    assert str(first.shelved_path) in dup.reasons[0]


def test_two_identical_recordings_in_one_deposit_are_queued_once(
    tmp_path: Path, clock: FixedClock
) -> None:
    deposit = tmp_path / "dep"
    deposit.mkdir()
    shutil.copyfile(INPUT / REMINDER, deposit / "a.wav")
    shutil.copyfile(INPUT / REMINDER, deposit / "b.wav")
    world = make_world(tmp_path, clock, deposit=deposit)
    got = ingest_deposit(world.deposit, world.env)
    assert sorted(i.disposition for i in got.items.values()) == [
        "DUPLICATE-EXACT",
        "QUEUED-TRANSCRIPTION",
    ]
    assert (
        len(json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))) == 1
    )


def test_a_suspect_transcript_is_ingested_and_flagged_for_a_look(
    tmp_path: Path, clock: FixedClock
) -> None:
    deposit = tmp_path / "dep"
    deposit.mkdir()
    shutil.copyfile(INPUT / REMINDER, deposit / REMINDER)
    world = make_world(tmp_path, clock, deposit=deposit)
    ingest_deposit(world.deposit, world.env)
    dropped = [{"at": 30.0, "why": "window taken for silence"}]
    rig = make_rig(tmp_path, clock, lambda _r: reply(TWO, duration=3.5, dropped=dropped))
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "INGESTED"
    assert any("transcript_suspect" in u for u in item.unsure), item.unsure
    text = build_report(
        world.data, since=clock.now().replace(year=2020), until=clock.now().replace(year=2030)
    ).text
    assert "transcript_suspect" in text.split("## Needs a look")[1].split("##")[0]


# -- nothing writes to an account except through the gate ---------------------------------------


def test_every_account_write_is_a_gate_attempt_and_a_refused_write_leaves_no_record(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    world.fake.fail[("POST", "/groups/30/items")] = (403, b"Forbidden")  # the account says no key
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "SHELVED-UNCATALOGUED" and item.record_key is None
    assert item.shelved_path is not None and item.shelved_path.is_file()  # filed, not catalogued
    assert not world.fake.items and "ZoteroWriteError" in item.reasons[0]
    attempts = read_data(world.data / "writes.jsonl")
    ops = [r["requested_operation"] for r in attempts if r["kind"] == "write_attempt"]
    assert "ref.create_item" in ops and "files.shelve" in ops
    assert not [
        r
        for r in attempts
        if r.get("requested_operation") == "ref.create_item" and r.get("result") == "confirmed"
    ]
    assert not [r for r in attempts if r.get("requested_operation") == "ref.attach_linked_file"]


def test_the_only_requests_that_reach_the_account_are_the_gates(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "INGESTED"
    posts = [r for r in world.fake.writes()]
    assert posts and all(r.method in ("POST", "PATCH") for r in posts)
    attempts = [r for r in read_data(world.data / "writes.jsonl") if r["kind"] == "write_attempt"]
    ref_attempts = [r for r in attempts if r["requested_operation"].startswith("ref.")]
    assert {r["requested_operation"] for r in ref_attempts} == {
        "ref.create_item",
        "ref.attach_linked_file",
    }
    assert all(r["decision"] == "ALLOWED" for r in ref_attempts)


def test_a_working_sidecar_folder_that_is_the_shelf_is_held_with_the_reason(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    shelf_extracts = world.tree / "_extracts"
    transcribe_queue(world.data, shelf_extracts, gateway=rig.gateway, clock=clock)
    (item,) = hand_back_transcripts(world.env, shelf_extracts)
    assert item.disposition == "HELD-TRANSCRIPTION" and "working" in item.reasons[0]
    assert not world.fake.writes()


# -- with no write key the write is planned and recorded as not sent ----------------------------


def test_with_no_write_key_a_transcribed_recording_is_planned_and_nothing_is_sent(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER, send=False)
    read_queue(world, rig)
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "PLANNED-NOT-SENT", (item.disposition, item.reasons)
    assert item.record_key is None and item.shelved_path is None
    planned = " | ".join(item.planned)
    for op in ("files.shelve", "ref.create_item audioRecording", "ref.attach_linked_file"):
        assert op in planned
    assert "no write key" in item.reasons[0]
    assert not world.fake.writes() and not world.fake.items
    assert not list(world.tree.rglob("*.wav")) and not (world.tree / "_extracts").exists()
    attempts = [
        r for r in read_data(world.data / "writes.jsonl") if r.get("kind") == "write_attempt"
    ]
    assert not attempts
    (row,) = [r for r in records.rows(world.data, "ingest_item") if r.get("from_transcription")]
    assert row["disposition"] == "PLANNED-NOT-SENT" and row["planned"] == item.planned


def test_a_planned_recording_stays_queued_and_is_handed_back_for_real_with_a_key(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER, send=False)
    read_queue(world, rig)
    hand_back_transcripts(world.env, work(world))
    (entry,) = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    assert entry["status"] == "transcribed" and "handed_back_at" not in entry
    world.env.send = True  # a later run with a write key
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "INGESTED" and item.record_key in world.fake.items
    (entry,) = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    assert entry["handed_back"] == "INGESTED" and entry["handed_back_at"]
    assert hand_back_transcripts(world.env, work(world)) == []


def test_the_report_says_a_planned_recording_was_not_sent(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER, send=False)
    read_queue(world, rig)
    hand_back_transcripts(world.env, work(world))
    text = build_report(
        world.data, since=clock.now() - timedelta(days=1), until=clock.now() + timedelta(days=1)
    ).text
    queued = text.split("## Queued")[1].split("##")[0]
    assert REMINDER in queued and "planned, not sent" in queued
    assert "Nothing ingested" in text.split("## Ingested")[1]


def test_a_held_recording_is_handed_back_once_even_with_no_write_key(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER, send=False)
    read_queue(world, rig)
    shutil.rmtree(work(world) / "stocktake_reminder")  # the sidecar is gone: held, not planned
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "HELD-TRANSCRIPTION"
    assert hand_back_transcripts(world.env, work(world)) == []


def test_with_no_write_key_the_writes_are_planned_and_none_is_sent(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, rig = build(tmp_path, clock, REMINDER)
    read_queue(world, rig)
    world.env.send = False
    (item,) = hand_back_transcripts(world.env, work(world))
    assert item.disposition == "PLANNED-NOT-SENT" and item.shelved_path is None
    assert any(p.startswith("ref.create_item audioRecording") for p in item.planned)
    assert not world.fake.writes() and not list(world.tree.rglob("*.wav"))
    (entry,) = json.loads((world.data / "transcription_queue.json").read_text(encoding="utf-8"))
    assert "handed_back_at" not in entry  # a run with a key takes it up
    world.env.send = True
    (again,) = hand_back_transcripts(world.env, work(world))
    assert again.disposition == "INGESTED" and again.record_key in world.fake.items
