"""Exit tests of increment I2 (local OCR, KH-62), with the real Tesseract.

Run on `ocr-01` (built in this increment, used while the detectors were written) and on the
image-only file of `deposit-01` (`scan_0042.pdf`, built before this increment, read once the
detectors were fixed). Each planted fault is one test and reports caught/of. The scorer reads the
truth files; nothing under `src/` does. Skipped, with the reason stated, where Tesseract is
not installed.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from ocr_rig import (
    FIXTURES_ROOT,
    cached,
    needs_tesseract,
    pages_of,
    read_reference,
    short_dir,
    similarity,
)

from knowledgeharness.claims.sidecar import find_sidecar
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.ingest.extract import delimiter_problem
from knowledgeharness.ingest.ocr import OcrOutcome, OcrSettings, TesseractEngine, ocr_file
from knowledgeharness.scoring import Rate

pytestmark = [pytest.mark.usefixtures("no_network"), needs_tesseract]

LEDGER = "ledger_scan.pdf"
GREEK = "greek_leaf.pdf"
LEDGER_SETTINGS = OcrSettings(lang="eng", dpi=200)
TRUTH = json.loads((FIXTURES_ROOT / "ocr-01" / "truth" / "TRUTH.json").read_text(encoding="utf-8"))
LEDGER_REF = read_reference(FIXTURES_ROOT / "ocr-01" / "truth" / "ocr-reference.txt")
GREEK_REF = read_reference(FIXTURES_ROOT / "ocr-01" / "truth" / "greek-reference.txt")
SIMILAR = 0.90  # word-sequence similarity a correctly read page reaches


@dataclass
class Run:
    pdf: Path
    tree: Path
    outcome: OcrOutcome

    @property
    def text(self) -> str:
        return (self.tree / "_extracts" / self.pdf.stem / "text.txt").read_text(encoding="utf-8")

    @property
    def pages(self) -> dict[int, str]:
        return pages_of(self.text)

    @property
    def meta(self) -> dict:  # type: ignore[type-arg]
        folder = self.tree / "_extracts" / self.pdf.stem
        return json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))

    def note(self, page: int) -> dict:  # type: ignore[type-arg]
        return self.meta["page_notes"][page - 1]


def engine() -> TesseractEngine:
    found = TesseractEngine.find()
    assert found is not None
    return found


def run_fixture(name: str, settings: OcrSettings) -> Run:
    tree = short_dir()
    run = prepare_run(FIXTURES_ROOT, "ocr-01", tree / "run")
    pdf = run / "input" / name
    outcome = ocr_file(pdf, tree / "_extracts", engine=engine(), settings=settings)
    return Run(pdf, tree, outcome)


def ledger() -> Run:
    run = cached("ledger", lambda: run_fixture(LEDGER, LEDGER_SETTINGS))
    assert isinstance(run, Run)
    return run


def greek() -> Run:
    run = cached("greek", lambda: run_fixture(GREEK, OcrSettings(lang="ell", dpi=200)))
    assert isinstance(run, Run)
    return run


# -- I2-1: the sidecar's page count matches the file and every page has a verdict ------------------


def test_i2_sidecar_page_count_matches_and_every_page_has_a_verdict() -> None:
    run = ledger()
    assert run.outcome.complete and run.outcome.pages == TRUTH["files"][LEDGER]["pages"]
    assert delimiter_problem(run.text, run.outcome.pages) is None
    verdicts = [run.note(n)["verdict"] for n in range(1, run.outcome.pages + 1)]
    assert all(v in ("OK", "LOW", "GARBLED", "BLANK", "ERROR") for v in verdicts)
    print(f"I2-1 pages with a verdict: {Rate(len(verdicts), run.outcome.pages)}")


def test_i2_the_sidecar_is_found_by_claim_checking_and_flagged_ocr() -> None:
    run = ledger()
    found = find_sidecar(run.tree, run.pdf.stem)
    assert found.sidecar is not None and found.sidecar.ocr is True
    assert len(found.sidecar.pages) == run.outcome.pages


# -- I2-2: a page planted upside down is turned and read -------------------------------------------


def test_i2_the_upside_down_page_is_turned_and_read() -> None:
    run = ledger()
    planted = TRUTH["files"][LEDGER]["plants"]["upside_down"]
    degrees = {int(k): v for k, v in TRUTH["files"][LEDGER]["turn_to_read"].items()}
    turned = [p for p in planted if run.note(p)["rotation"] == degrees[p]]
    read = [p for p in planted if similarity(run.pages[p], LEDGER_REF[p]) >= SIMILAR]
    print(
        f"I2-2 upside-down pages turned: {Rate(len(turned), len(planted))}, read: "
        f"{Rate(len(read), len(planted))}"
    )
    assert turned == planted and read == planted


def test_i2_the_sideways_page_is_turned_and_read_in_order() -> None:
    run = ledger()
    planted = TRUTH["files"][LEDGER]["plants"]["sideways"]
    degrees = {int(k): v for k, v in TRUTH["files"][LEDGER]["turn_to_read"].items()}
    turned = [p for p in planted if run.note(p)["rotation"] == degrees[p]]
    read = [p for p in planted if similarity(run.pages[p], LEDGER_REF[p]) >= SIMILAR]
    print(
        f"I2-2 sideways pages turned: {Rate(len(turned), len(planted))}, read: "
        f"{Rate(len(read), len(planted))}"
    )
    assert turned == planted and read == planted


def test_i2_pages_that_are_upright_are_not_turned() -> None:
    run = ledger()
    upright = [1, 3, 5]
    turned = [p for p in upright if run.note(p)["rotation"] != 0]
    print(f"I2-2 upright pages turned by mistake: {Rate(len(turned), len(upright))}")
    assert turned == []


# -- I2-3: a planted two-column page is caught as collapsed ----------------------------------------


def test_i2_the_two_column_page_is_caught_as_collapsed_and_read_in_order() -> None:
    run = ledger()
    planted = TRUTH["files"][LEDGER]["plants"]["two_column"]
    caught = [p for p in planted if run.note(p)["collapsed"] is True]
    in_order = [p for p in planted if similarity(run.pages[p], LEDGER_REF[p]) >= SIMILAR]
    print(
        f"I2-3 two-column pages caught as collapsed: {Rate(len(caught), len(planted))}, "
        f"read in column order: {Rate(len(in_order), len(planted))}"
    )
    assert caught == planted and in_order == planted
    assert run.note(planted[0])["second_pass"] == {"kind": "columns", "kept": True}


def test_i2_pages_in_one_column_are_not_called_collapsed_and_get_no_second_pass() -> None:
    run = ledger()
    single = [1, 2, 5, 6]
    false_alarms = [p for p in single if run.note(p)["collapsed"]]
    extra_passes = [p for p in single if run.note(p)["second_pass"] is not None]
    print(
        f"I2-3 false collapse alarms: {Rate(len(false_alarms), len(single))}, "
        f"second passes on pages that read fine: {Rate(len(extra_passes), len(single))}"
    )
    assert false_alarms == [] and extra_passes == []


# -- the verdicts, planted page by page ------------------------------------------------------------


def test_i2_each_verdict_is_as_labelled_and_low_and_garbled_stay_apart() -> None:
    run = ledger()
    labelled = {int(k): v for k, v in TRUTH["files"][LEDGER]["verdicts"].items()}
    right = [p for p, v in labelled.items() if run.note(p)["verdict"] == v]
    print(f"I2-4 verdicts as labelled: {Rate(len(right), len(labelled))}")
    assert sorted(right) == sorted(labelled)
    assert run.note(5)["verdict"] == "LOW" and run.note(7)["verdict"] == "GARBLED"
    assert run.outcome.status == "ocr_suspect"  # a garbled page makes the file suspect


def test_i2_clean_pages_are_read_accurately() -> None:
    run = ledger()
    clean = [1]
    scores = {p: similarity(run.pages[p], LEDGER_REF[p]) for p in clean}
    print(f"I2-4 clean-page similarity: {scores}")
    assert all(s >= 0.95 for s in scores.values())


def test_i2_the_blank_page_has_no_text() -> None:
    run = ledger()
    assert run.pages[4].strip() == "" and run.note(4)["verdict"] == "BLANK"


# -- non-Latin script: read as it lies -------------------------------------------------------------


def test_i2_a_greek_page_is_read_and_a_greek_page_upside_down_is_left_as_it_lies() -> None:
    run = greek()
    assert run.outcome.complete and delimiter_problem(run.text, 2) is None
    assert similarity(run.pages[1], GREEK_REF[1]) >= 0.85
    assert run.note(1)["verdict"] == "OK"
    assert run.note(2)["rotation"] == 0, "a non-Latin page is not turned"
    assert run.note(2)["verdict"] != "GARBLED"


# -- I2-5: a run stopped by its budget resumes and gives the same sidecar --------------------------


def test_i2_a_run_stopped_by_its_budget_resumes_to_the_same_sidecar() -> None:
    whole = ledger()
    tree = short_dir()
    run = prepare_run(FIXTURES_ROOT, "ocr-01", tree / "run")
    pdf = run / "input" / LEDGER
    ticks = iter(range(1000))
    stopped = ocr_file(
        pdf,
        tree / "_extracts",
        engine=engine(),
        settings=OcrSettings(lang="eng", dpi=200, budget_seconds=2.5),
        timer=lambda: float(next(ticks)),
    )
    assert not stopped.complete and stopped.pages_done == 2
    assert not (tree / "_extracts" / pdf.stem / "text.txt").exists()
    resumed = ocr_file(pdf, tree / "_extracts", engine=engine(), settings=LEDGER_SETTINGS)
    assert resumed.complete and resumed.reused == 2
    folder = tree / "_extracts" / pdf.stem
    same = [
        name
        for name in ("text.txt", "text.meta.json")
        if (folder / name).read_bytes() == (whole.tree / "_extracts" / pdf.stem / name).read_bytes()
    ]
    print(f"I2-5 sidecar files identical after a stop and a resume: {Rate(len(same), 2)}")
    assert same == ["text.txt", "text.meta.json"]
    assert pdf.read_bytes() == (whole.pdf).read_bytes(), "the source is unchanged"


# -- the image-only file of deposit-01, through the queue I1 writes --------------------------------


def test_i2_the_image_only_file_of_the_deposit_is_queued_and_read() -> None:
    from in_rig import IMAGE_ONLY, make_world

    from knowledgeharness.clock import FixedClock
    from knowledgeharness.ingest import ingest_deposit
    from knowledgeharness.ingest.ocr import ocr_queue

    def build() -> object:
        import datetime as dt

        tmp = short_dir()
        clock = FixedClock(dt.datetime(2026, 11, 15, 12, 0, 0, tzinfo=dt.UTC))
        world = make_world(tmp, clock)
        ingest_deposit(world.deposit, world.env)
        done = ocr_queue(
            world.data, world.tree / "_extracts", engine=engine(), settings=OcrSettings(),
            clock=clock,
        )  # fmt: skip
        return world, done

    built = cached("deposit", build)
    assert isinstance(built, tuple)
    world, done = built
    stem = Path(IMAGE_ONLY).stem
    folder = world.tree / "_extracts" / stem
    text = (folder / "text.txt").read_text(encoding="utf-8")
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    reference = read_reference(FIXTURES_ROOT / "deposit-01" / "truth" / "ocr-reference.txt")
    pages = pages_of(text)
    assert len(done) == 1 and done[0].complete
    assert delimiter_problem(text, 4) is None and meta["page_count"] == 4
    assert all(n["verdict"] for n in meta["page_notes"])
    scores = {p: round(similarity(pages[p], reference[p]), 3) for p in (1, 2, 3, 4)}
    print(f"I2-D deposit-01 scan_0042 similarity by page: {scores}")
    print(
        f"I2-D rotations: {[n['rotation'] for n in meta['page_notes']]}, "
        f"collapsed: {[n['collapsed'] for n in meta['page_notes']]}, "
        f"verdicts: {[n['verdict'] for n in meta['page_notes']]}"
    )
    assert meta["page_notes"][1]["rotation"] == 180, "the planted upside-down page was turned"
    # Tesseract 5.3.4 reads this two-column page in column order at its first pass, so the page is
    # not `collapsed`; what must hold is that no page comes out read across (the next test puts
    # the detector to a row-wise read of this very page).
    assert all(s >= SIMILAR for s in scores.values())
    queue = json.loads((world.data / "ocr_queue.json").read_text(encoding="utf-8"))
    assert queue[0]["status"] in ("ocr_complete", "ocr_suspect") and queue[0]["pages_done"] == 4


def test_i2_the_collapse_detector_on_row_wise_reads_of_the_deposit_pages() -> None:
    """The deposit's two-column page is read in order at the first pass, so nothing reaches the
    detector there. Segmentation 4 and 6 read it across; the detector is put to those reads, and
    to the same reads of the pages that are not in two columns."""
    import pypdfium2 as pdfium

    from knowledgeharness.ingest.ocr.layout import collapse_gutter
    from knowledgeharness.ingest.ocr.page import render

    eng = engine()
    doc = pdfium.PdfDocument(str(FIXTURES_ROOT / "deposit-01" / "input" / "scan_0042.pdf"))
    caught, false_alarms = 0, 0
    for number in (1, 2, 3, 4):
        image = render(doc[number - 1], 300)
        if number == 2:
            image = image.rotate(180)  # the page is stored upside down; read it upright
        for psm in (4, 6):
            found = collapse_gutter(image, eng.recognise(image, lang="eng", psm=psm), 300)
            if number == 3:
                caught += found is not None
            else:
                false_alarms += found is not None
    print(
        f"I2-D collapsed reads of the two-column page caught: {Rate(caught, 2)}; "
        f"false alarms on the other pages' reads: {Rate(false_alarms, 6)}"
    )
    assert caught == 2 and false_alarms == 0


def test_i2_the_deposit_scan_is_handed_back_and_shelved_with_the_identity_its_page_gives() -> None:
    """Owner answer 5, with the real engine: the finished file of `deposit-01` continues through
    identity, shelving, the catalogue and the receipt. The scorer reads the reference text for the
    front matter the page should give; nothing under `src/` reads it."""
    import dataclasses
    import datetime as dt

    from in_rig import IMAGE_ONLY, make_world

    from knowledgeharness.clock import FixedClock
    from knowledgeharness.ingest import ingest_deposit
    from knowledgeharness.ingest.front import read_front_matter
    from knowledgeharness.ingest.handback import hand_back
    from knowledgeharness.ingest.ocr import ocr_queue
    from knowledgeharness.ingest.pdfdoc import load_document

    tmp = short_dir()
    clock = FixedClock(dt.datetime(2026, 11, 15, 12, 0, 0, tzinfo=dt.UTC))
    world = make_world(tmp, clock)
    ingest_deposit(world.deposit, world.env)
    ocr_queue(
        world.data, world.tree / "_extracts", engine=engine(), settings=OcrSettings(), clock=clock
    )
    items = hand_back(world.env, world.tree / "_extracts")
    reference = read_reference(FIXTURES_ROOT / "deposit-01" / "truth" / "ocr-reference.txt")
    ref_doc = dataclasses.replace(
        load_document(world.deposit / IMAGE_ONLY), pages=tuple(reference[n] for n in (1, 2, 3, 4))
    )
    wanted = read_front_matter(ref_doc)
    (item,) = items
    got = item.identity.front if item.identity else None
    print(f"I2-H handed back: {item.disposition}; title read {got.title if got else None!r}")
    if wanted.title is None:
        # the page opens with running prose: no front matter to read, so the file is held for
        # lack of a title, as a text-layer PDF that opens the same way is (increment I1)
        assert item.disposition == "HELD-NO-TITLE" and got is not None and got.title is None
        assert item.record_key is None and item.shelved_path is None
        return
    assert item.disposition == "INGESTED", (item.disposition, item.reasons)
    assert got is not None and similarity(got.title or "", wanted.title) >= SIMILAR
    assert item.shelved_path is not None and item.shelved_path.is_file()
    assert item.record_key in world.fake.items and item.gates["receipt"] == "ok"
    folder = world.tree / "_extracts" / item.shelved_path.stem
    assert delimiter_problem((folder / "text.txt").read_text(encoding="utf-8"), 4) is None


def test_i2_a_scanned_front_page_read_by_the_engine_is_ingested_with_its_own_identity() -> None:
    """Owner answer 5, real engine, a page that has front matter: title, authors and the
    citation line are read from the OCR'd first page and the file is shelved and catalogued."""
    import datetime as dt

    from in_rig import make_world
    from ocr_rig import scan_pdf
    from PIL import Image, ImageDraw, ImageFont

    from knowledgeharness.clock import FixedClock
    from knowledgeharness.ingest import ingest_deposit
    from knowledgeharness.ingest.handback import hand_back
    from knowledgeharness.ingest.ocr import ocr_queue

    lines = [
        "Lamp Oil and Licences in the Harbour Parishes",
        "Ingrid Lindgren and Tunde Abara",
        "Harbour Economic Review 7 (2): 40-57 (2021)",
    ]
    font = ImageFont.load_default(size=34)
    img = Image.new("L", (1240, 1000), 255)
    draw = ImageDraw.Draw(img)
    for n, line in enumerate(lines):
        draw.text((80, 100 + 70 * n), line, font=font, fill=0)
    tmp = short_dir()
    scan_pdf(tmp / "dep" / "scan_0300.pdf", [img])
    clock = FixedClock(dt.datetime(2026, 11, 15, 12, 0, 0, tzinfo=dt.UTC))
    world = make_world(tmp, clock, deposit=tmp / "dep")
    ingest_deposit(world.deposit, world.env)
    ocr_queue(
        world.data, world.tree / "_extracts", engine=engine(), settings=OcrSettings(), clock=clock
    )
    (item,) = hand_back(world.env, world.tree / "_extracts")
    got = item.identity.front if item.identity else None
    print(f"I2-H front page read: {got}")
    assert item.disposition == "INGESTED", (item.disposition, item.reasons)
    assert got is not None and similarity(got.title or "", lines[0]) >= SIMILAR
    assert got.authors == ("Lindgren", "Abara") and got.year == "2021"
    assert item.shelved_path is not None and item.shelved_path.is_file()
    assert item.record_key in world.fake.items and item.gates["receipt"] == "ok"
