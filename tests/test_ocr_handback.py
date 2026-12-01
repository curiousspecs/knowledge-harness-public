"""Increment I2, owner answer 5: a finished OCR file goes back to ingestion and continues through
its remaining gates (identity, catalogue, shelving, receipt, report), as I1 does for a text-layer
PDF. Runs on the stub engine, so it runs everywhere; the real-engine run is in test_ocr_i2.py.
No test reads a truth file.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from in_rig import World, make_world
from ocr_rig import (
    GOOD_TEXT,
    JUNK_TEXT,
    StubEngine,
    marker_page,
    pages_of,
    recognition,
    scan_pdf,
    wrapped,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit, records
from knowledgeharness.ingest.handback import hand_back
from knowledgeharness.ingest.ocr import OcrSettings, ocr_queue
from knowledgeharness.ingest.report import build_report

pytestmark = pytest.mark.usefixtures("no_network")

FRONT = [
    "Lamp Oil and Licences in the Harbour Parishes",
    "Ingrid Lindgren and Tunde Abara",
    "Harbour Economic Review 7 (2): 40-57 (2021)",
]
SCAN = "scan_0100.pdf"


def front_reader(image, lang, psm):  # type: ignore[no-untyped-def]
    if image.size != (360, 480):  # a page the stub cannot read
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)
    return recognition("\n".join(FRONT + wrapped(GOOD_TEXT)))


def build(tmp_path: Path, clock: FixedClock, sizes: list[tuple[int, int]]) -> tuple[World, Path]:
    deposit = tmp_path / "dep"
    scan_pdf(deposit / SCAN, [marker_page("upright", s) for s in sizes])
    world = make_world(tmp_path, clock, deposit=deposit)
    ingest_deposit(world.deposit, world.env)
    return world, world.tree / "_extracts"


def read_queue(world: World) -> None:
    ocr_queue(
        world.data, world.tree / "_extracts", engine=StubEngine(front_reader),
        settings=OcrSettings(dpi=72), clock=world.clock,
    )  # fmt: skip


def test_a_finished_ocr_file_continues_through_every_remaining_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)] * 2)
    read_queue(world)
    done = hand_back(world.env, extracts)
    assert len(done) == 1
    item = done[0]
    assert item.disposition == "INGESTED", (item.disposition, item.reasons)
    assert item.identity is not None and item.identity.front.title == FRONT[0]
    assert item.shelved_path is not None and item.shelved_path.is_file()
    assert item.shelved_path.name.startswith("Lindgren")
    assert item.record_key and item.record_key in world.fake.items
    assert item.gates["receipt"] == "ok" and item.receipt is not None
    folder = world.tree / "_extracts" / item.shelved_path.stem
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    assert meta["ocr"] is True and meta["page_count"] == 2
    assert sorted(pages_of((folder / "text.txt").read_text(encoding="utf-8"))) == [1, 2]
    extra = world.fake.items[item.record_key]["data"]["extra"]
    assert "OCR" in extra
    queue = json.loads((world.data / "ocr_queue.json").read_text(encoding="utf-8"))
    assert queue[0]["handed_back_at"] and queue[0]["record_key"] == item.record_key
    rows = [r for r in records.rows(world.data, "ingest_item") if r.get("from_ocr")]
    assert len(rows) == 1 and rows[0]["disposition"] == "INGESTED"


def test_the_report_lists_the_file_as_ingested_and_no_longer_as_queued(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)])
    read_queue(world)
    hand_back(world.env, extracts)
    text = build_report(
        world.data, since=clock.now().replace(year=2020), until=clock.now().replace(year=2030)
    ).text
    queued = text.split("## Queued")[1].split("##")[0]
    assert SCAN not in queued, queued
    assert "Lindgren" in text.split("## Ingested")[1]


def test_a_file_still_waiting_for_ocr_is_not_picked_up_and_nothing_is_written(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)])
    writes = len(world.fake.writes())
    assert hand_back(world.env, extracts) == []
    assert len(world.fake.writes()) == writes
    assert not list(world.tree.rglob("*.pdf"))


def test_a_file_is_handed_back_once(tmp_path: Path, clock: FixedClock) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)])
    read_queue(world)
    assert len(hand_back(world.env, extracts)) == 1
    writes = len(world.fake.writes())
    assert hand_back(world.env, extracts) == []
    assert len(world.fake.writes()) == writes


def test_a_sidecar_made_from_other_bytes_is_held_not_shelved(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)] * 2)
    read_queue(world)
    meta_path = extracts / "scan_0100" / "text.meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["source_sha256"] = "0" * 64
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    (item,) = hand_back(world.env, extracts)
    assert item.disposition == "HELD-OCR" and "bytes" in item.reasons[0]
    assert item.shelved_path is None and item.record_key is None
    assert not list(world.tree.rglob("*.pdf"))


def test_a_sidecar_with_the_wrong_page_count_is_held(tmp_path: Path, clock: FixedClock) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)] * 2)
    read_queue(world)
    text_path = extracts / "scan_0100" / "text.txt"
    text_path.write_text("===== PAGE 1 =====\nonly one page\n", encoding="utf-8")
    (item,) = hand_back(world.env, extracts)
    assert item.disposition == "HELD-OCR" and item.record_key is None


def test_a_suspect_ocr_file_is_ingested_and_flagged_for_a_look(
    tmp_path: Path, clock: FixedClock
) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480), (361, 480)])
    read_queue(world)
    (item,) = hand_back(world.env, extracts)
    assert item.disposition == "INGESTED"
    assert any("ocr_suspect" in u and "GARBLED" in u for u in item.unsure), item.unsure
    text = build_report(
        world.data, since=clock.now().replace(year=2020), until=clock.now().replace(year=2030)
    ).text
    assert "ocr_suspect" in text.split("## Needs a look")[1].split("##")[0]


def test_ocr_that_read_no_text_is_held(tmp_path: Path, clock: FixedClock) -> None:
    world, extracts = build(tmp_path, clock, [(360, 480)])
    ocr_queue(
        world.data, extracts, engine=StubEngine(lambda *_a: recognition("")),
        settings=OcrSettings(dpi=72), clock=clock,
    )  # fmt: skip
    (item,) = hand_back(world.env, extracts)
    assert item.disposition == "HELD-OCR" and item.record_key is None
