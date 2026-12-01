"""The page logic and the run logic of local OCR (increment I2), on a stub engine.

What is under test is what the harness decides: which pages are read at all, when a page is
turned, when a second pass runs, when two columns have been read across, how a run stops and
resumes, and that nothing is written beside the source. The stub answers from the pixels it is
given, so these tests run where Tesseract is not installed.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import pypdfium2 as pdfium
import pytest
from ocr_rig import (
    BLANK_PAGE,
    GOOD_TEXT,
    JUNK_TEXT,
    UPRIGHT,
    UPSIDE_DOWN,
    StubEngine,
    columns_image,
    marker_page,
    marker_state,
    recognition,
    scan_pdf,
    single_column_image,
    words_of,
    wrapped,
)
from PIL import Image

from knowledgeharness.cli import main
from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import queue
from knowledgeharness.ingest.extract import delimiter_problem
from knowledgeharness.ingest.ocr import (
    InPlaceError,
    OcrSettings,
    Recognition,
    TesseractEngine,
    Word,
    ocr_file,
    ocr_queue,
    read_page,
)
from knowledgeharness.ingest.ocr.layout import collapse_gutter, find_gutter
from knowledgeharness.ingest.ocr.quality import BLANK, GARBLED, LOW, OK
from knowledgeharness.ingest.ocr.run import render_dpi
from knowledgeharness.scoring import Rate

SETTINGS = OcrSettings(lang="eng", dpi=72)
PLAIN = ["lamp", "tide", "pier", "board", "keeper", "oil", "wick", "harbour"]


def page_of(path: Path, number: int = 1) -> pdfium.PdfPage:
    return pdfium.PdfDocument(str(path))[number - 1]


# -- the page: which pages are read, which are turned ------------------------------------------


def test_a_page_with_a_text_layer_is_copied_and_never_read(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "t.pdf", ["The keeper trimmed the wick. " * 8])
    engine = StubEngine()
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert engine.calls == []
    assert result.note.source == "text-layer" and "keeper trimmed" in result.text


def test_an_upright_page_is_read_once(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPRIGHT)])
    engine = StubEngine()
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert engine.calls == [("read", 3, 360), ("osd", 0, 360)]
    assert result.note.verdict == OK and result.note.rotation == 0
    assert result.note.second_pass is None and not result.note.collapsed


@pytest.mark.parametrize("hint", [180, None, 90])
def test_an_upside_down_page_is_turned_by_word_score(tmp_path: Path, hint: int | None) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPSIDE_DOWN)])
    engine = StubEngine(hint=hint)  # a wrong hint (90) does not decide: the best score does
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert result.note.rotation == 180 and result.note.verdict == OK
    assert result.text.startswith("The harbour board")
    assert result.note.second_pass is None


def test_a_page_that_reads_as_words_but_is_set_sideways_is_turned_when_the_engine_says_so(
    tmp_path: Path,
) -> None:
    """Rotated text can read as real words in a scrambled order: the first read looks fine."""
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPSIDE_DOWN)])
    words = GOOD_TEXT.split()
    scrambled = " ".join(words[1::2] + words[0::2])

    def reader(image: Image.Image, lang: str, psm: int) -> Recognition:
        if marker_state(image) == UPRIGHT:
            return recognition("\n".join(wrapped(GOOD_TEXT)))
        return recognition("\n".join(wrapped(scrambled)))

    result = read_page(page_of(pdf), 1, StubEngine(reader, hint=180), SETTINGS)
    assert result.note.rotation == 180 and result.text.startswith("The harbour board")
    unhinted = read_page(page_of(pdf), 1, StubEngine(reader, hint=None), SETTINGS)
    assert unhinted.note.rotation == 0, "without a hint a plausible read is left alone"


def test_a_wrong_hint_does_not_turn_an_upright_page(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPRIGHT)])
    result = read_page(page_of(pdf), 1, StubEngine(hint=180), SETTINGS)
    assert result.note.rotation == 0 and result.text.startswith("The harbour board")


def test_a_turned_read_that_is_only_a_little_better_is_not_taken(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPSIDE_DOWN)])

    def reader_for(good_when_turned: int):  # type: ignore[no-untyped-def]
        def reader(image: Image.Image, lang: str, psm: int) -> Recognition:
            if marker_state(image) == UPRIGHT:
                return recognition(
                    " ".join(["lamp"] * good_when_turned + ["qzxv"] * (21 - good_when_turned))
                )
            return recognition(" ".join(["lamp"] * 9 + ["qzxv"] * 12))

        return reader

    # first read: 9 good of 21 (garbled). A turned read needs max(9 * 1.25, 9 + 5) = 14 good.
    assert read_page(page_of(pdf), 1, StubEngine(reader_for(13)), SETTINGS).note.rotation == 0
    assert read_page(page_of(pdf), 1, StubEngine(reader_for(14)), SETTINGS).note.rotation == 180


def test_a_turned_page_must_beat_the_first_read_by_a_margin(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPSIDE_DOWN)])

    def same_everywhere(image: Image.Image, lang: str, psm: int) -> Recognition:
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)

    result = read_page(page_of(pdf), 1, StubEngine(same_everywhere), SETTINGS)
    assert result.note.rotation == 0 and result.note.verdict == GARBLED


def test_a_non_latin_page_is_read_as_it_lies(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPSIDE_DOWN)])
    engine = StubEngine(hint=180)
    result = read_page(page_of(pdf), 1, engine, OcrSettings(lang="ell", dpi=72))
    assert [c for c in engine.calls if c[0] == "osd"] == [], "no orientation hint for Greek"
    assert [c for c in engine.calls if c[:2] == ("read", 3)] == [("read", 3, 360)]
    assert result.note.rotation == 0 and result.note.verdict != GARBLED


def test_a_blank_page_is_blank_and_costs_one_read(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(BLANK_PAGE)])
    engine = StubEngine()
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert result.note.verdict == BLANK and engine.reads == 1


def test_a_short_clean_page_is_low_and_is_not_turned_or_reread(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPRIGHT)])

    def short(image: Image.Image, lang: str, psm: int) -> Recognition:
        return recognition("Ledger of the North Mole Lamp kept for the Harbour Board")

    engine = StubEngine(short)
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert result.note.verdict == LOW and engine.reads == 1


# -- the second pass: suspect pages only ---------------------------------------------------------


def test_a_garbled_page_gets_a_second_pass_and_keeps_it_only_if_better(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPRIGHT)])

    def better_at_psm4(image: Image.Image, lang: str, psm: int) -> Recognition:
        if psm == 4:
            return recognition("\n".join(wrapped(GOOD_TEXT)))
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)

    result = read_page(page_of(pdf), 1, StubEngine(better_at_psm4), SETTINGS)
    assert result.note.second_pass == {"kind": "psm4", "kept": True}
    assert result.note.verdict == OK and result.note.psm == 4

    def never_better(image: Image.Image, lang: str, psm: int) -> Recognition:
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)

    engine = StubEngine(never_better)
    result = read_page(page_of(pdf), 1, engine, SETTINGS)
    assert result.note.second_pass == {"kind": "psm4", "kept": False}
    assert result.note.verdict == GARBLED and result.note.psm == 3


def test_a_page_that_reads_fine_gets_no_second_pass(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "s.pdf", [marker_page(UPRIGHT)] * 3)
    engine = StubEngine()
    results = [read_page(page_of(pdf, n), n, engine, SETTINGS) for n in (1, 2, 3)]
    assert all(r.note.second_pass is None for r in results)
    assert all(psm == 3 for kind, psm, _ in engine.calls if kind == "read")


# -- collapsed columns ----------------------------------------------------------------------------


def crossing_read(rows: int = 12) -> Recognition:
    """What a row-wise read of a two-column page looks like: every line has words on both sides
    of the gutter (left column x 40..380, right column x 386..726)."""
    words: list[Word] = []
    for n in range(rows):
        for k, x in enumerate((40, 120, 200, 280)):
            words.append(Word(PLAIN[(n + k) % 8], 90.0, x, 60 + 30 * n, 60, 12, 1, 1, n + 1))
        for k, x in enumerate((386, 466, 546, 626)):
            words.append(Word(PLAIN[(n + k + 4) % 8], 90.0, x, 60 + 30 * n, 60, 12, 1, 1, n + 1))
    return Recognition(tuple(words))


def column_read(rows: int = 12) -> Recognition:
    """The right read: the left column's lines, then the right column's lines."""
    words: list[Word] = []
    for side, xs in enumerate(((40, 120, 200, 280), (386, 466, 546, 626))):
        for n in range(rows):
            for k, x in enumerate(xs):
                word = PLAIN[(n + k + 3 * side) % 8]
                words.append(Word(word, 90.0, x, 60 + 30 * n, 60, 12, 1 + side, 1, n + 1))
    return Recognition(tuple(words))


def test_a_gutter_is_found_between_two_columns_and_not_in_one() -> None:
    gutter = find_gutter(columns_image(), dpi=72)
    assert gutter is not None and 375 <= gutter.left <= 386 and 380 <= gutter.right <= 388
    assert find_gutter(single_column_image(), dpi=72) is None
    assert find_gutter(Image.new("L", (400, 400), 255), dpi=72) is None


def test_a_full_width_heading_does_not_hide_the_gutter() -> None:
    assert find_gutter(columns_image(heading=True), dpi=72) is not None


def test_two_columns_read_across_are_caught_as_collapsed() -> None:
    found = collapse_gutter(columns_image(), crossing_read(), dpi=72)
    assert found is not None


def test_two_columns_read_correctly_are_not_collapsed() -> None:
    assert collapse_gutter(columns_image(), column_read(), dpi=72) is None


def test_a_single_column_is_never_collapsed() -> None:
    assert collapse_gutter(single_column_image(), crossing_read(), dpi=72) is None


def test_a_table_with_one_word_cells_is_not_two_columns_of_prose() -> None:
    words: list[Word] = []
    for n in range(12):
        words.append(Word("term", 90.0, 100, 60 + 30 * n, 60, 12, 1, 1, n + 1))
        words.append(Word("gloss", 90.0, 500, 60 + 30 * n, 60, 12, 1, 1, n + 1))
    assert collapse_gutter(columns_image(), Recognition(tuple(words)), dpi=72) is None


def test_a_collapsed_page_is_cut_at_the_gutter_and_read_by_column(tmp_path: Path) -> None:
    img = columns_image()
    pdf = scan_pdf(tmp_path / "c.pdf", [img])
    crops: list[int] = []

    def reader(image: Image.Image, lang: str, psm: int) -> Recognition:
        if image.width == img.width:  # the whole page: rows read across
            return crossing_read()
        crops.append(image.width)  # a column crop: its own words only
        return recognition(("left column " if len(crops) == 1 else "right column ") * 24)

    engine = StubEngine(reader)
    result = read_page(page_of(pdf), 1, engine, OcrSettings(lang="eng", dpi=72))
    assert result.note.collapsed is True
    assert result.note.second_pass == {"kind": "columns", "kept": True}
    assert result.text.index("left column") < result.text.index("right column")
    assert len(crops) == 2 and all(w < img.width for w in crops)
    assert [psm for kind, psm, w in engine.calls if kind == "read" and w < img.width] == [4, 4]


def test_a_collapsed_page_the_column_read_does_not_improve_stays_as_read(tmp_path: Path) -> None:
    img = columns_image()
    pdf = scan_pdf(tmp_path / "c.pdf", [img])

    def reader(image: Image.Image, lang: str, psm: int) -> Recognition:
        if image.width == img.width:
            return crossing_read()
        return Recognition(())  # the column crops read as nothing

    result = read_page(page_of(pdf), 1, StubEngine(reader), OcrSettings(lang="eng", dpi=72))
    assert result.note.collapsed is True
    assert result.note.second_pass == {"kind": "columns", "kept": False}


# -- the run: budget, resume, never in place, the sidecar ------------------------------------------


def five_page_scan(tmp_path: Path) -> Path:
    states = [UPRIGHT, UPSIDE_DOWN, BLANK_PAGE, UPRIGHT, UPSIDE_DOWN]
    return scan_pdf(tmp_path / "src" / "scan.pdf", [marker_page(s) for s in states])


def tree_state(folder: Path) -> dict[str, str]:
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def test_the_run_writes_one_delimiter_per_page_and_a_verdict_per_page(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    out = ocr_file(pdf, tmp_path / "ex", engine=StubEngine(), settings=SETTINGS)
    text = (tmp_path / "ex" / "scan" / "text.txt").read_text(encoding="utf-8")
    meta = json.loads((tmp_path / "ex" / "scan" / "text.meta.json").read_text(encoding="utf-8"))
    assert out.complete and out.pages == 5 and delimiter_problem(text, 5) is None
    assert meta["page_count"] == 5 and meta["ocr"] is True and len(meta["page_notes"]) == 5
    assert [n["verdict"] for n in meta["page_notes"]] == [OK, OK, BLANK, OK, OK]
    assert [n["rotation"] for n in meta["page_notes"]] == [0, 180, 0, 0, 180]
    assert meta["source_sha256"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert not (tmp_path / "ex" / "scan" / "ocr_parts").exists()
    assert out.status == "ocr_complete"
    print(f"pages with a verdict: {Rate(len(meta['page_notes']), 5)}")


def test_the_source_is_never_written(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    before = tree_state(pdf.parent)
    ocr_file(pdf, tmp_path / "ex", engine=StubEngine(), settings=SETTINGS)
    assert tree_state(pdf.parent) == before, "OCR wrote beside or into the source"


def test_an_output_folder_that_is_the_sources_own_folder_is_refused(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    before = tree_state(pdf.parent)
    for target in (pdf.parent, pdf.parent / "sub"):
        with pytest.raises(InPlaceError):
            ocr_file(pdf, target, engine=StubEngine(), settings=SETTINGS)
    assert tree_state(pdf.parent) == before
    assert not (pdf.parent / "scan").exists() and not (pdf.parent / "sub").exists()


def ticker() -> object:
    counter = itertools.count()
    return lambda: float(next(counter))


def test_a_run_stopped_by_its_budget_resumes_to_the_same_sidecar(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    whole = StubEngine()
    ocr_file(pdf, tmp_path / "whole", engine=whole, settings=SETTINGS)

    first = StubEngine()
    stopped = ocr_file(
        pdf,
        tmp_path / "part",
        engine=first,
        settings=OcrSettings(lang="eng", dpi=72, budget_seconds=2.5),
        timer=ticker(),  # type: ignore[arg-type]
    )
    assert not stopped.complete and stopped.pages_done == 2 and stopped.status == "queued"
    assert not (tmp_path / "part" / "scan" / "text.txt").exists(), "no half sidecar"
    parts = sorted(p.name for p in (tmp_path / "part" / "scan" / "ocr_parts").iterdir())
    assert parts == ["p000001.json", "p000002.json"]

    second = StubEngine()
    done = ocr_file(pdf, tmp_path / "part", engine=second, settings=SETTINGS)
    assert done.complete and done.reused == 2
    assert len(first.calls) + len(second.calls) == len(whole.calls), "no page was read twice"
    for name in ("text.txt", "text.meta.json"):
        a = (tmp_path / "whole" / "scan" / name).read_bytes()
        b = (tmp_path / "part" / "scan" / name).read_bytes()
        assert a == b, f"{name} differs between an uninterrupted run and a resumed one"
    assert not (tmp_path / "part" / "scan" / "ocr_parts").exists()


def test_a_part_made_under_other_settings_is_not_reused(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    ocr_file(
        pdf,
        tmp_path / "ex",
        engine=StubEngine(),
        settings=OcrSettings(lang="eng", dpi=72, budget_seconds=2.5),
        timer=ticker(),  # type: ignore[arg-type]
    )
    engine = StubEngine()
    done = ocr_file(pdf, tmp_path / "ex", engine=engine, settings=OcrSettings(lang="eng", dpi=96))
    assert done.complete and done.reused == 0


def test_a_part_that_is_torn_or_for_another_file_is_not_reused(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)
    ocr_file(
        pdf,
        tmp_path / "ex",
        engine=StubEngine(),
        settings=OcrSettings(lang="eng", dpi=72, budget_seconds=2.5),
        timer=ticker(),  # type: ignore[arg-type]
    )
    parts = tmp_path / "ex" / "scan" / "ocr_parts"
    (parts / "p000002.json").write_text('{"key": "x"', encoding="utf-8")  # torn
    done = ocr_file(pdf, tmp_path / "ex", engine=StubEngine(), settings=SETTINGS)
    assert done.complete and done.reused == 1


def test_a_page_whose_read_raises_is_marked_and_the_run_goes_on(tmp_path: Path) -> None:
    pdf = five_page_scan(tmp_path)

    def reader(image: Image.Image, lang: str, psm: int) -> Recognition:
        if marker_state(image) == BLANK_PAGE:
            raise RuntimeError("engine fell over")
        return StubEngine().recognise(image, lang=lang, psm=psm)

    out = ocr_file(pdf, tmp_path / "ex", engine=StubEngine(reader), settings=SETTINGS)
    text = (tmp_path / "ex" / "scan" / "text.txt").read_text(encoding="utf-8")
    assert out.complete and "[OCR ERROR page 3]" in text
    assert out.verdicts.get("ERROR") == 1 and out.status == "ocr_suspect"


def test_the_file_status_follows_the_pages(tmp_path: Path) -> None:
    pdf = scan_pdf(tmp_path / "src" / "j.pdf", [marker_page(UPRIGHT), marker_page(UPRIGHT)])

    def junk(image: Image.Image, lang: str, psm: int) -> Recognition:
        return recognition("\n".join(wrapped(JUNK_TEXT)), conf=20.0)

    out = ocr_file(pdf, tmp_path / "ex", engine=StubEngine(junk), settings=SETTINGS)
    assert out.verdicts == {GARBLED: 2} and out.status == "ocr_suspect"


def test_render_resolution_is_capped_and_floored() -> None:
    assert render_dpi(595, 842, OcrSettings(dpi=300)) == 300  # A4: longest edge 3508 px
    capped = render_dpi(3000, 2000, OcrSettings(dpi=300))  # a large sheet
    assert capped * 3000 / 72 <= 4200 and capped >= 60
    assert render_dpi(30000, 20000, OcrSettings(dpi=300)) == 60
    assert render_dpi(595, 842, OcrSettings(dpi=150)) == 150


def test_words_of_helper_lays_words_on_lines() -> None:
    ws = words_of(["ab cd", "ef"])
    assert [w.line for w in ws] == [1, 1, 2]


# -- the queue and the command ---------------------------------------------------------------------


def queued(tmp_path: Path, clock: FixedClock, files: list[Path]) -> Path:
    data = tmp_path / "data"
    for f in files:
        sha = hashlib.sha256(f.read_bytes() if f.exists() else f.name.encode()).hexdigest()
        queue.add_entry(
            data,
            queue.OCR,
            {"file": f.name, "sha256": sha, "pages": 5, "path": str(f)},
            clock=clock,
        )
    return data


def test_the_queue_is_read_and_each_entry_gets_its_status(
    tmp_path: Path, clock: FixedClock
) -> None:
    pdf = five_page_scan(tmp_path)
    ghost = tmp_path / "src" / "ghost.pdf"
    data = queued(tmp_path, clock, [pdf, ghost])
    done = ocr_queue(data, tmp_path / "ex", engine=StubEngine(), settings=SETTINGS, clock=clock)
    assert [o.complete for o in done] == [True, False]
    entries = {e["file"]: e for e in queue.read_queue(data, queue.OCR)}
    assert (
        entries["scan.pdf"]["status"] == "ocr_complete" and entries["scan.pdf"]["pages_done"] == 5
    )
    assert entries["scan.pdf"]["verdicts"] == {OK: 4, BLANK: 1}
    assert entries["ghost.pdf"]["status"] == "ocr_failed" and entries["ghost.pdf"]["error"]
    assert (tmp_path / "ex" / "scan" / "text.txt").is_file()
    # a finished entry is not read again, a failed one is not retried without a look
    again = StubEngine()
    ocr_queue(data, tmp_path / "ex", engine=again, settings=SETTINGS, clock=clock)
    assert again.calls == []


def test_a_queue_entry_stopped_by_the_budget_stays_queued_with_its_progress(
    tmp_path: Path, clock: FixedClock
) -> None:
    pdf = five_page_scan(tmp_path)
    data = queued(tmp_path, clock, [pdf])
    ocr_queue(
        data,
        tmp_path / "ex",
        engine=StubEngine(),
        settings=OcrSettings(lang="eng", dpi=72, budget_seconds=2.5),
        clock=clock,
        timer=ticker(),  # type: ignore[arg-type]
    )
    entry = queue.read_queue(data, queue.OCR)[0]
    assert entry["status"] == "queued" and entry["pages_done"] == 2
    ocr_queue(data, tmp_path / "ex", engine=StubEngine(), settings=SETTINGS, clock=clock)
    assert queue.read_queue(data, queue.OCR)[0]["status"] == "ocr_complete"


def test_the_command_says_not_checked_when_tesseract_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(TesseractEngine, "find", classmethod(lambda cls: None))
    profile = tmp_path / "profile.toml"
    profile.write_text(f'data_root = "{(tmp_path / "data").as_posix()}"\n', encoding="utf-8")
    code = main(["--profile", str(profile), "ingest", "ocr", "--sources", str(tmp_path / "tree")])
    captured = capsys.readouterr()
    assert code == 2 and "not checked" in captured.err and "Tesseract" in captured.err
