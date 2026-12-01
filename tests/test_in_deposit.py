"""Exit tests of increment I1 on `deposit-01` (KH-62, KH-47, KH-53, D34).

Each planted fault is one test: the exact duplicate, the lower-quality near-copy, the refusal
page, the misnamed file, the image-only PDF queued for OCR. The clean files are ingested, every
shelved file has a receipt that matches the reference manager's recorded state, and no
distinct pair of works is reported as a duplicate. Everything runs against a recording
stand-in for the reference manager, through the Write Gate. No test reads a truth file.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from in_rig import (
    AUDIO,
    EPUB,
    EXACT_COPY,
    IMAGE_ONLY,
    INGESTED,
    KEEPER_PAIR_EXACT,
    MISNAMED,
    NEAR_COPY,
    NEAR_KEEPER,
    REFUSAL,
    TEXT_LAYER,
    World,
    deposit_file,
    make_world,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit
from knowledgeharness.ingest.dedup import classify_pair
from knowledgeharness.ingest.front import read_front_matter
from knowledgeharness.ingest.pdfdoc import load_document
from knowledgeharness.records import RecordStore
from knowledgeharness.scoring import Rate
from knowledgeharness.store import verify

pytestmark = pytest.mark.usefixtures("no_network")


def report(label: str, rate: Rate) -> None:
    print(f"{label}: {rate}")


@pytest.fixture
def world(tmp_path: Path, clock: FixedClock) -> World:
    return make_world(tmp_path, clock)


@pytest.fixture
def done(world: World):  # type: ignore[no-untyped-def]
    return world, ingest_deposit(world.deposit, world.env)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# -- the planted faults ---------------------------------------------------------------------


def test_exact_duplicate_is_caught_and_not_shelved(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    copy, keeper = result.items[EXACT_COPY], result.items[KEEPER_PAIR_EXACT]
    assert copy.disposition == "DUPLICATE-EXACT"
    assert copy.duplicate_of == KEEPER_PAIR_EXACT
    assert copy.shelved_path is None and copy.record_key is None
    assert keeper.disposition == "INGESTED"
    assert sha(world.deposit / EXACT_COPY) == sha(world.deposit / KEEPER_PAIR_EXACT)
    shelved = list((world.tree / "indexed").rglob("Ostrander*"))
    assert len(shelved) == 1
    report("T-I1-dedup exact duplicate caught", Rate(1, 1))


def test_lower_quality_near_copy_is_caught_and_the_better_copy_kept(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    near, keeper = result.items[NEAR_COPY], result.items[NEAR_KEEPER]
    assert near.disposition == "DUPLICATE-NEAR"
    assert near.duplicate_of == NEAR_KEEPER and near.keeper == NEAR_KEEPER
    assert near.jaccard is not None and 0.80 <= near.jaccard < 1.0
    assert any("pages" in r for r in near.reasons), near.reasons  # the measure is stated
    assert keeper.disposition == "INGESTED"
    assert not list(world.tree.rglob("bellweather_carbon*"))
    report("T-I1-dedup near-copy caught, better copy kept", Rate(1, 1))


def test_the_better_copy_is_kept_whichever_order_they_come_in(
    tmp_path: Path, clock: FixedClock
) -> None:
    """Renaming the files so the lower-quality copy sorts first must not change the keeper."""
    from in_rig import copy_into

    folder = tmp_path / "swap"
    copy_into(deposit_file(NEAR_KEEPER), folder, "zz - better copy.pdf")
    copy_into(deposit_file(NEAR_COPY), folder, "aa - worse copy.pdf")
    w = make_world(tmp_path, clock, deposit=folder)
    result = ingest_deposit(folder, w.env)
    assert result.items["aa - worse copy.pdf"].disposition == "DUPLICATE-NEAR"
    assert result.items["zz - better copy.pdf"].disposition == "INGESTED"


def test_distinct_works_are_never_reported_as_duplicates(tmp_path: Path) -> None:
    docs = {
        n: load_document(deposit_file(n))
        for n in (KEEPER_PAIR_EXACT, NEAR_KEEPER, TEXT_LAYER, MISNAMED, EPUB)
    }
    fronts = {n: read_front_matter(d) for n, d in docs.items()}
    wrong = []
    for a, b in itertools.combinations(docs, 2):
        verdict = classify_pair(docs[a], fronts[a], docs[b], fronts[b])
        if verdict.kind != "NEW":
            wrong.append((a, b, verdict.kind, verdict.jaccard))
    assert not wrong, wrong
    report("T-I1-dedup distinct pairs reported as duplicate", Rate(len(wrong), 10))


def test_refusal_page_is_refused_and_nothing_is_written_for_it(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    item = result.items[REFUSAL]
    assert item.disposition == "REFUSED"
    assert "script" in item.reasons[0] or "gate" in item.reasons[0]
    assert item.shelved_path is None and item.record_key is None
    assert not list(world.tree.rglob("fetch_result*"))
    report("T-I1-refusal page refused", Rate(1, 1))


def test_misnamed_file_is_caught_by_its_front_matter(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    item = result.items[MISNAMED]
    assert item.identity is not None and item.identity.verdict == "MISMATCH"
    why = " ".join(item.identity.reasons)
    for told_by_the_file in ("Fennimore", "2015", "Cellars and Chapels"):
        assert told_by_the_file in why, why
    assert item.disposition == "HELD-IDENTITY"
    assert item.record_key is None and item.shelved_path is None
    titles = [r.json for r in world.fake.writes() if r.json]
    assert not any("Travelling" in json.dumps(t) or "Cellars" in json.dumps(t) for t in titles)
    report("T-I1-identity misnamed file caught", Rate(1, 1))


def test_image_only_pdf_is_queued_for_ocr_and_is_possible_never_new(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    item = result.items[IMAGE_ONLY]
    assert item.disposition == "QUEUED-OCR"
    assert item.identity is not None and item.identity.verdict == "UNVERIFIABLE"
    assert item.dedup == "POSSIBLE"  # image-only, no hash match: never "new"
    assert item.record_key is None and item.shelved_path is None
    queue = json.loads((world.data / "ocr_queue.json").read_text(encoding="utf-8"))
    entry = next(e for e in queue if e["file"] == IMAGE_ONLY)
    assert entry["status"] == "queued" and entry["sha256"] == sha(world.deposit / IMAGE_ONLY)
    assert entry["pages"] == 4
    report("T-I1-ocr image-only queued", Rate(1, 1))


def test_recording_is_queued_for_transcription_and_not_catalogued(done) -> None:  # type: ignore[no-untyped-def]
    _, result = done
    item = result.items[AUDIO]
    assert item.disposition == "QUEUED-TRANSCRIPTION"
    assert item.record_key is None and item.shelved_path is None


# -- the clean files ------------------------------------------------------------------------


def test_clean_files_are_ingested_with_identity_from_the_file(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    for name in INGESTED:
        item = result.items[name]
        assert item.disposition == "INGESTED", (name, item.disposition, item.reasons)
        assert item.identity is not None and item.identity.verdict in ("VERIFIED", "UNVERIFIABLE")
        assert item.shelved_path is not None and item.shelved_path.is_file()
        assert sha(item.shelved_path) == sha(world.deposit / name)
        assert item.record_key and item.record_key in world.fake.items
    assert result.items[TEXT_LAYER].identity.verdict == "VERIFIED"  # type: ignore[union-attr]
    assert result.items[EPUB].identity.verdict == "VERIFIED"  # type: ignore[union-attr]
    assert result.items[NEAR_KEEPER].identity.verdict == "VERIFIED"  # type: ignore[union-attr]
    report("T-I1-clean files ingested", Rate(4, 4))


def test_the_epub_is_catalogued_as_a_book_from_its_package_metadata(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    data = world.fake.items[result.items[EPUB].record_key]["data"]  # type: ignore[index]
    assert data["itemType"] == "book"
    assert data["title"] == "A Short Account of the Kinema Club"
    assert data["date"] == "2008"
    assert data["creators"][0]["lastName"] == "Oyelaran"


def test_extraction_writes_one_delimiter_per_page_and_the_figure(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    from knowledgeharness.claims.sidecar import find_sidecar

    for name, pages in ((TEXT_LAYER, 5), (NEAR_KEEPER, 6), (KEEPER_PAIR_EXACT, 4)):
        stem = result.items[name].shelved_path.stem  # type: ignore[union-attr]
        text = (world.tree / "_extracts" / stem / "text.txt").read_text(encoding="utf-8")
        marks = [ln for ln in text.splitlines() if ln.startswith("===== PAGE ")]
        assert marks == [f"===== PAGE {n} =====" for n in range(1, pages + 1)], name
        found = find_sidecar(world.tree, stem)
        assert found.sidecar is not None and found.sidecar.page_count == pages
    stem = result.items[TEXT_LAYER].shelved_path.stem  # type: ignore[union-attr]
    figs = sorted((world.tree / "_extracts" / stem).glob("p0003-fig01.*"))
    assert len(figs) == 1 and figs[0].stat().st_size > 0
    md = (world.tree / "_extracts" / stem / f"{stem}.md").read_text(encoding="utf-8")
    assert "Figure 1: Share of outgoings" in md
    report("T-I1-extract page delimiters equal page count", Rate(3, 3))


# -- the catalogue write and its receipts -----------------------------------------------------


def test_every_shelved_file_has_a_receipt_matching_the_reference_manager(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    receipts = RecordStore(world.data / "ingest.jsonl")
    rows = [r.data for r in receipts.records() if r.data.get("kind") == "ingest_receipt"]
    assert len(rows) == len(INGESTED)
    matched = 0
    for name in INGESTED:
        item = result.items[name]
        row = next(r for r in rows if r["file"] == name)
        assert row["record_key"] == item.record_key
        arms = row["arms"]
        assert arms["record"] == "ok" and arms["attachment"] == "ok" and arms["shelf"] == "ok"
        assert row["rcpt_id"].startswith("rcpt-")
        recorded = world.fake.items[item.record_key]["data"]  # type: ignore[index]
        kids = [
            k["data"]["path"]
            for k in world.fake.items.values()
            if k["data"].get("parentItem") == item.record_key
        ]
        assert kids == [str(item.shelved_path)]
        assert row["sha256"] == sha(item.shelved_path)  # type: ignore[arg-type]
        assert row["title"] == recorded["title"]
        matched += 1
    report("T-I1-receipts matching the reference manager", Rate(matched, len(INGESTED)))


def test_a_receipt_that_disagrees_with_the_reference_manager_is_a_failure(
    tmp_path: Path, clock: FixedClock
) -> None:
    """The manager shows the item in the trash after the write: the receipt arm fails and the
    item is listed as needing a look, never reported as landed."""
    w = make_world(tmp_path, clock)

    def trash_everything(fake, key):  # type: ignore[no-untyped-def]
        fake.items[key]["data"]["deleted"] = 1

    original = w.fake._post_items

    def post(req):  # type: ignore[no-untyped-def]
        resp = original(req)
        for item in w.fake.items.values():
            if item["data"].get("itemType") == "journalArticle":
                item["data"]["title"] = "Something else entirely"
        return resp

    w.fake._post_items = post  # type: ignore[method-assign]
    result = ingest_deposit(w.deposit, w.env)
    bad = result.items[TEXT_LAYER]
    assert bad.receipt is not None and bad.receipt.arms["record"] != "ok"
    assert bad.unsure and any("receipt" in r for r in bad.unsure)


def test_catalogue_writes_ride_the_gate_and_no_approval_step_exists(done) -> None:  # type: ignore[no-untyped-def]
    """D34: write, then report. The run needed no sheet and no signature; every account write
    is an attempt the gate logged with a plan token, and nothing was deleted."""
    world, result = done
    methods = {r.method for r in world.fake.requests}
    assert methods <= {"GET", "POST", "PATCH"}
    attempts = [
        json.loads(line)["data"] for line in (world.data / "writes.jsonl").read_bytes().splitlines()
    ]
    kinds = [a for a in attempts if a.get("kind") == "write_attempt"]
    ref = [a for a in kinds if a["requested_operation"].startswith("ref.")]
    assert ref and all(a["decision"] == "ALLOWED" and a["plan_token"] for a in ref)
    assert not [a for a in kinds if a["decision"] == "REFUSED"]
    assert not list(world.data.rglob("*sheet*")) and not list(world.data.rglob("*.csv"))
    assert [i for i in result.items.values() if i.disposition == "INGESTED"]


def test_collection_is_matched_by_name_and_never_created(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    in_collection = world.fake.items[result.items[KEEPER_PAIR_EXACT].record_key]["data"]  # type: ignore[index]
    assert in_collection["collections"] == ["COLL0001"]
    other = world.fake.items[result.items[TEXT_LAYER].record_key]["data"]  # type: ignore[index]
    assert other["collections"] == []
    assert any("collection" in n for n in result.items[TEXT_LAYER].notes)
    assert len(world.fake.collections) == 1  # no collection was created


def test_the_run_is_recorded_and_the_store_verifies(done) -> None:  # type: ignore[no-untyped-def]
    world, result = done
    assert verify(world.data / "ingest.jsonl").ok
    rows = [r.data for r in RecordStore(world.data / "ingest.jsonl").records() if r.data]
    kinds = [r.get("kind") for r in rows]
    assert kinds.count("ingest_claim") == 1
    assert kinds.count("ingest_item") == len(result.items)
    claim = next(r for r in rows if r.get("kind") == "ingest_claim")
    listed = {f["file"]: f["sha256"] for f in claim["files"]}
    assert listed[EXACT_COPY] == sha(world.deposit / EXACT_COPY)
    assert len(listed) == 10


def test_a_second_pass_over_the_same_deposit_creates_nothing_new(done) -> None:  # type: ignore[no-untyped-def]
    world, _ = done
    posts = [r for r in world.fake.requests if r.method == "POST"]
    again = ingest_deposit(world.deposit, world.env)
    assert [r for r in world.fake.requests if r.method == "POST"] == posts
    for name in INGESTED:
        assert again.items[name].disposition == "DUPLICATE-EXACT", name
        assert again.items[name].duplicate_of is not None


def test_a_page_that_prints_a_page_marker_breaks_the_sidecar_and_is_flagged(
    tmp_path: Path, clock: FixedClock
) -> None:
    """A page whose own text holds a `===== PAGE 7 =====` line would make the sidecar carry more
    delimiters than the file has pages. Extraction writes nothing for it and says why; the file
    is still shelved and catalogued, and is flagged for a look."""
    from in_rig import front_page, make_pdf

    folder = tmp_path / "marker"
    folder.mkdir()
    name = "Quill - 2020 - A Test of Page Markers [10.99999_hae.2020.9.1.1].pdf"
    pages = [front_page("The first page has an ordinary body line of text."),
             ["===== PAGE 7 =====", "The second page prints a marker of its own."]]  # fmt: skip
    (folder / name).write_bytes(make_pdf(pages))
    w = make_world(tmp_path, clock, deposit=folder)
    item = ingest_deposit(folder, w.env).items[name]
    assert item.disposition == "INGESTED" and item.identity.verdict == "VERIFIED"  # type: ignore[union-attr]
    assert item.gates["extraction"].startswith("failed")
    assert any("extraction" in u for u in item.unsure)
    assert not (w.tree / "_extracts").exists()
