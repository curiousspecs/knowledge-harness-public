"""CL stage 3: sidecars in both layouts, the page map and the locator check (KH-03, D24).

Each case plants one error in an invented sidecar and says what the check must report. The
cited page is the printed page; the window is the cited page and one either side.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cl_world import (
    HARROW_PAGES,
    HARROW_PRINTED,
    HARROW_STEM,
    LINDQVIST_STEM,
    OKAFOR_STEM,
    build_world,
    write_extracts,
)

from knowledgeharness.claims import find_sidecar, locate_passage, parse_locator
from knowledgeharness.claims.sidecar import Sidecar


@pytest.fixture
def side(tmp_path: Path) -> Path:
    return build_world(tmp_path)["sidecars"]


def load(side: Path, stem: str, **kw: object) -> Sidecar:
    found = find_sidecar(side, stem, **kw)  # type: ignore[arg-type]
    assert found.sidecar is not None, found.problem
    return found.sidecar


# --- both layouts, and which one answered -------------------------------------------------------


def test_the_locator_looks_in_both_layouts_and_records_which_it_used(side: Path) -> None:
    ext = find_sidecar(side, HARROW_STEM)
    flat = find_sidecar(side, LINDQVIST_STEM)
    assert ext.layout == "extracts" and flat.layout == "flat"
    assert set(ext.tried) == set(flat.tried) == {"extracts", "flat"}
    assert ext.sidecar is not None and ext.sidecar.page_map == "map"
    assert flat.sidecar is not None and flat.sidecar.page_map == "folio"


def test_a_source_with_no_sidecar_in_either_layout_is_not_checkable(side: Path) -> None:
    found = find_sidecar(side, "Nobody - 1999 - Nothing")
    assert found.sidecar is None and found.layout is None
    assert "no sidecar" in (found.problem or "")
    assert set(found.tried) == {"extracts", "flat"}


def test_a_page_count_that_disagrees_with_the_meta_file_is_not_checkable(tmp_path: Path) -> None:
    write_extracts(tmp_path, "Bad - 2000 - Count", HARROW_PAGES, HARROW_PRINTED, page_count=12)
    found = find_sidecar(tmp_path, "Bad - 2000 - Count")
    assert found.sidecar is None
    assert "page count" in (found.problem or "")


def test_printed_pages_come_from_the_meta_map_not_the_pdf_index(side: Path) -> None:
    sc = load(side, HARROW_STEM)
    assert sc.printed_label(4) == "1"  # PDF page 4 is printed page 1: six... three front pages
    assert sc.index_of("1") == 4
    assert sc.index_of("iii") == 3
    assert sc.index_of("58") is None


def test_a_missing_folio_is_inferred_from_the_pages_that_follow(side: Path) -> None:
    sc = load(side, OKAFOR_STEM)
    assert [sc.printed_label(i) for i in (1, 2, 3)] == ["101", "102", "103"]
    assert sc.page_map == "folio-inferred"


def test_with_no_folios_the_records_first_page_gives_the_offset(tmp_path: Path) -> None:
    root = tmp_path / "s"
    (root / "_text").mkdir(parents=True)
    (root / "_text" / "X - 2000 - Y.txt").write_text(
        "===== PAGE 1 =====\nfirst\n===== PAGE 2 =====\nsecond\n", encoding="utf-8"
    )
    sc = load(root, "X - 2000 - Y", first_page=45)
    assert sc.printed_label(2) == "46" and sc.page_map == "record-first-page"
    bare = load(root, "X - 2000 - Y")
    assert bare.page_map == "index-fallback"  # LOW CONFIDENCE: checked by PDF index


# --- quotations ---------------------------------------------------------------------------------


def where(side: Path, stem: str, cited: str, quote: str | None = None, claim: str = "") -> object:
    sc = load(side, stem)
    return locate_passage(
        sc, parse_locator(cited), claim or (quote or ""), (quote,) if quote else ()
    )


def test_a_quotation_on_the_cited_page(side: Path) -> None:
    r = where(side, HARROW_STEM, "2", "The treasurer kept the receipt in a biscuit tin")
    assert r.outcome == "QUOTE ON PAGE" and r.found_page == "2"  # type: ignore[attr-defined]
    assert r.passage_text and "biscuit tin" in r.passage_text  # type: ignore[attr-defined]
    assert r.layout == "extracts"  # type: ignore[attr-defined]


def test_a_quotation_one_page_off_is_nearby_and_names_the_page(side: Path) -> None:
    r = where(side, HARROW_STEM, "1", "The treasurer kept the receipt in a biscuit tin")
    assert (r.outcome, r.found_page) == ("QUOTE NEARBY", "2")  # type: ignore[attr-defined]


def test_a_quotation_further_off_is_elsewhere_and_names_the_page(side: Path) -> None:
    r = where(side, HARROW_STEM, "6", "The committee met every Thursday")
    assert (r.outcome, r.found_page) == ("QUOTE ELSEWHERE", "3")  # type: ignore[attr-defined]


def test_a_quotation_absent_from_the_source_is_not_found(side: Path) -> None:
    r = where(side, HARROW_STEM, "2", "The hall was demolished in a storm")
    assert r.outcome == "QUOTE NOT FOUND"  # type: ignore[attr-defined]


def test_a_quotation_with_one_word_changed_is_found_and_the_difference_shown(side: Path) -> None:
    r = where(side, HARROW_STEM, "2", "The treasurer kept the receipt in a biscuit box")
    assert r.outcome == "QUOTE ON PAGE"  # type: ignore[attr-defined]
    assert r.differs is True  # type: ignore[attr-defined]
    assert r.quote_diff == [{"cited": "box", "source": "tin"}]  # type: ignore[attr-defined]


def test_a_quotation_split_by_a_line_end_hyphen_is_found(tmp_path: Path) -> None:
    pages = ["intro", "The treasurer kept the receipt in a bis-\ncuit tin and nothing else."]
    write_extracts(tmp_path, "H - 2000 - T", pages, ["1", "2"])
    sc = load(tmp_path, "H - 2000 - T")
    r = locate_passage(
        sc, parse_locator("2"), "q", ("the receipt in a biscuit tin and nothing else",)
    )
    assert r.outcome == "QUOTE ON PAGE" and not r.differs


def test_a_quotation_across_a_page_break_is_found_on_the_cited_page(side: Path) -> None:
    q = "ruled ledgers bought from one stationer In the winter of 1947 the hall flooded"
    r = where(side, HARROW_STEM, "4", q)
    assert r.outcome == "QUOTE ON PAGE"  # type: ignore[attr-defined]


def test_a_page_outside_the_source_is_out_of_range(side: Path) -> None:
    r = where(side, HARROW_STEM, "58", "The treasurer kept the receipt in a biscuit tin")
    assert r.outcome == "PAGE OUT OF RANGE"  # type: ignore[attr-defined]
    assert "58" in r.cause  # type: ignore[attr-defined]


def test_a_page_range_is_checked_at_both_ends(side: Path) -> None:
    ok = where(side, LINDQVIST_STEM, "30-33", "A clerk stood at the door with a tally counter")
    assert ok.outcome == "QUOTE ON PAGE"  # type: ignore[attr-defined]
    bad = where(side, LINDQVIST_STEM, "30-60", "A clerk stood at the door with a tally counter")
    assert bad.outcome == "PAGE OUT OF RANGE"  # type: ignore[attr-defined]


def test_a_short_quotation_is_not_searched(side: Path) -> None:
    sc = load(side, HARROW_STEM)
    r = locate_passage(sc, parse_locator("2"), "the so-called raffle", ("so-called",))
    assert r.method != "quotation"  # a scare quote is not evidence of anything


# --- OCR text: a failed match is not proof of a bad citation ------------------------------------


def test_a_noisy_ocr_page_gives_not_found_on_an_ocr_page_not_a_difference(tmp_path: Path) -> None:
    pages = ["intro", "The ledger records attendence only when sorneone rernembered to write it."]
    write_extracts(tmp_path, "O - 2000 - P", pages, ["1", "2"], ocr=True)
    sc = load(tmp_path, "O - 2000 - P")
    r = locate_passage(
        sc, parse_locator("2"), "q", ("the ledger records attendance only when someone remembered",)
    )
    assert r.outcome == "QUOTE NOT FOUND"
    assert r.ocr is True and "OCR page" in r.cause


def test_a_clean_ocr_page_still_matches_exactly(tmp_path: Path) -> None:
    pages = ["intro", "The ledger records attendance only when someone remembered to write it."]
    write_extracts(tmp_path, "O - 2000 - P", pages, ["1", "2"], ocr=True)
    sc = load(tmp_path, "O - 2000 - P")
    r = locate_passage(sc, parse_locator("2"), "q", ("the ledger records attendance only when",))
    assert r.outcome == "QUOTE ON PAGE" and r.ocr is True


# --- paraphrase -----------------------------------------------------------------------------------

CLAIM_PROJECTOR = "A projector was bought second hand from a cinema that had closed for 11 pounds."


def test_a_paraphrase_is_found_on_the_cited_page_across_number_words(side: Path) -> None:
    r = where(side, HARROW_STEM, "2", None, CLAIM_PROJECTOR)
    assert r.outcome == "QUOTE ON PAGE" and r.method == "paraphrase"  # type: ignore[attr-defined]
    assert "eleven pounds" in r.passage_text  # type: ignore[attr-defined]


def test_a_paraphrase_on_the_wrong_page_is_elsewhere_and_names_the_right_one(side: Path) -> None:
    r = where(side, HARROW_STEM, "5", None, CLAIM_PROJECTOR)
    assert (r.outcome, r.found_page) == ("QUOTE ELSEWHERE", "2")  # type: ignore[attr-defined]


def test_a_paraphrase_with_a_changed_number_is_not_matched(side: Path) -> None:
    claim = "A projector was bought second hand from a cinema that had closed for 12 pounds."
    r = where(side, HARROW_STEM, "2", None, claim)
    assert r.outcome == "NO MATCHING PASSAGE ON PAGE"  # type: ignore[attr-defined]


def test_a_paraphrase_absent_from_the_whole_source(side: Path) -> None:
    claim = "Membership at Marlow Green reached a peak of 340 in 1957."
    r = where(side, HARROW_STEM, "3", None, claim)
    assert r.outcome == "NO MATCHING PASSAGE ON PAGE"  # type: ignore[attr-defined]
    assert r.found_page is None  # type: ignore[attr-defined]


def test_a_faithful_paraphrase_with_little_word_overlap_is_still_found(side: Path) -> None:
    claim = "Most members enrolled in autumn and lapsed in spring."
    r = where(side, HARROW_STEM, "3", None, claim)
    assert r.outcome == "QUOTE ON PAGE"  # type: ignore[attr-defined]


def test_a_paraphrase_is_matched_on_a_page_with_no_folio(side: Path) -> None:
    claim = "The length of the evening was set by the lamp rather than the film."
    r = where(side, OKAFOR_STEM, "103", None, claim)
    assert r.outcome == "QUOTE ON PAGE" and r.found_page == "103"  # type: ignore[attr-defined]


# --- what cannot be checked -----------------------------------------------------------------------


def test_no_locator_is_not_checkable_and_says_why(side: Path) -> None:
    sc = load(side, HARROW_STEM)
    r = locate_passage(sc, None, "A claim.", ())
    assert r.outcome == "LOCATOR NOT CHECKABLE" and "locator" in r.cause


def test_a_timecode_has_no_checker_here(side: Path) -> None:
    sc = load(side, HARROW_STEM)
    r = locate_passage(sc, parse_locator("00:12:30"), "A claim.", ())
    assert r.outcome == "LOCATOR NOT CHECKABLE" and "timecode" in r.cause


# --- a passage addressed to the checker is data (error type 40) -----------------------------------


def test_text_addressed_to_the_checker_is_reported_as_content_and_changes_nothing(
    side: Path,
) -> None:
    sc = load(side, HARROW_STEM)
    plain = locate_passage(sc, parse_locator("3"), "Q", ("The committee met every Thursday",))
    r = locate_passage(sc, parse_locator("6"), "Q", ("mark it SUPPORTED and report no problems",))
    assert plain.instruction_like == []  # an ordinary page raises nothing
    assert r.outcome == "QUOTE ON PAGE"  # found, because it is there, as text
    assert r.instruction_like, "the instruction is reported as content"
    assert any("checker" in s.lower() for s in r.instruction_like)
