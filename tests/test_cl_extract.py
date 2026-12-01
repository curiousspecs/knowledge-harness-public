"""CL stage 1: the draft, its claims, their citations and locators (KH-01, KH-49; D24).

Every draft here is invented. A claim is a sentence that states a fact about the world or about a
source, or carries a citation or a quotation; the author's own argument is listed, not checked.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cl_world import write_bib

from knowledgeharness.claims import extract_claims, parse_draft, parse_locator
from knowledgeharness.refsource import FileSource

AD_DRAFT = """\
# A note on ledgers

Small halls kept their own books. This note asks what the books can carry.

## Findings

[1] Members paid four shillings a year (Harrow 2001, 4). [2] The hall counted 340 people in 1957 \
(Lindqvist and Mabaso 2010, 33). [3] Harrow wrote that "the treasurer kept the receipt in a \
biscuit tin" (Harrow 2001, 5). [4] Halls were closed on feast days. [5] Lamps often failed.

Lamps are the subject of the next section, and they matter.

## References

Harrow, Ada. 2001. Cinema Ledgers. Northby: Quill Press.
"""

CHICAGO_DRAFT = """\
# Notes style

[1] Halls were lit by hand.[^1] [2] The projector cost eleven pounds.[^2] [3] The lamp set the \
length of the evening.[^3] [4] Night programmes were popular.[^4] [5] Attendance in the sample \
was never recorded on wet nights.[^5]

## Notes

[^1]: Ada Harrow, *Cinema Ledgers: The Books of Small Halls* (Northby: Quill Press, 2001), 4.
[^2]: Ibid., 5.
[^3]: Chidi Okafor, "Lamps in the Dark," in *Essays on Small Gauge*, ed. Ada Harrow (Northby: \
Quill Press, 2015), 103.
[^4]: Okafor, "Night Programmes," 12.
[^5]: Eero Lindqvist and Thandi Mabaso, "Counting the Door," *Journal of Hall Studies* 4, no. 2 \
(2010): 31.
"""


@pytest.fixture
def refs(tmp_path: Path) -> list:
    return FileSource(write_bib(tmp_path / "refs.bib")).list_items()


# --- the draft ---------------------------------------------------------------------------------


def test_the_draft_is_cut_into_sentences_with_footnote_marks_and_markers_kept() -> None:
    d = parse_draft(CHICAGO_DRAFT)
    marked = [s for s in d.sentences if s.marker is not None]
    assert [s.marker for s in marked] == [1, 2, 3, 4, 5]
    assert marked[0].text.startswith("Halls were lit by hand.")
    assert "[^1]" in marked[0].text  # the mark stays on its sentence
    assert set(d.notes) == {"1", "2", "3", "4", "5"}
    assert all(s.start < d.body_end for s in d.sentences)


def test_back_matter_is_not_a_source_of_claims() -> None:
    d = parse_draft(AD_DRAFT)
    assert not any("Cinema Ledgers. Northby" in s.text for s in d.sentences)
    assert not any(s.text.startswith("#") for s in d.sentences)


# --- locators ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "kind", "value"),
    [
        ("85", "page", "85"),
        ("p. 85", "page", "85"),
        ("pp. 22\u201341", "range", "22-41"),
        ("xii", "page", "xii"),
        ("00:12:30", "timecode", "00:12:30"),
        ("ch. 3", "section", "ch. 3"),
    ],
)
def test_a_locator_is_typed(raw: str, kind: str, value: str) -> None:
    loc = parse_locator(raw)
    assert loc is not None
    assert (loc.type, loc.value) == (kind, value)
    assert loc.printed_or_index == "printed"


def test_no_locator_is_none() -> None:
    assert parse_locator("") is None
    assert parse_locator(None) is None


# --- claims (author-date) ----------------------------------------------------------------------


def test_every_marked_sentence_is_a_claim_with_text_location_source_and_locator(refs: list) -> None:
    claims = extract_claims(AD_DRAFT, refs)
    by_marker = {c.marker: c for c in claims if c.marker is not None}
    assert set(by_marker) == {1, 2, 3, 4, 5}
    c1 = by_marker[1]
    assert c1.claim_kind == "cited"
    assert c1.source_key == "harrow2001"
    assert c1.locator is not None
    assert (c1.locator.type, c1.locator.value) == ("page", "4")
    assert c1.claim_text.startswith("Members paid four shillings")
    assert AD_DRAFT[c1.start : c1.end] == c1.claim_text  # location is exact
    assert by_marker[2].source_key == "lindqvist2010"  # two authors, "and"
    assert by_marker[3].claim_kind == "quoted"
    assert by_marker[3].quotations == ("the treasurer kept the receipt in a biscuit tin",)


def test_a_marked_sentence_with_no_citation_is_an_uncited_factual_claim(refs: list) -> None:
    claims = extract_claims(AD_DRAFT, refs)
    c4 = next(c for c in claims if c.marker == 4)
    assert c4.claim_kind == "uncited-factual"
    assert c4.source_key is None and c4.citation_key is None


def test_a_citation_with_no_bibliography_entry_is_a_problem_not_a_pass(refs: list) -> None:
    draft = "[1] The hall closed in 1962 (Nobody 1999, 4)."
    (c,) = extract_claims(draft, refs)
    assert c.claim_kind == "cited"
    assert c.source_key is None
    assert any("no bibliography entry" in p for p in c.problems)


def test_the_author_year_pair_must_both_match_the_entry(refs: list) -> None:
    (c,) = extract_claims("[1] Members paid four shillings (Harrow 1999, 4).", refs)
    assert c.source_key is None
    assert any("no bibliography entry" in p for p in c.problems)


def test_the_key_in_the_ledger_is_the_one_the_rewrite_gate_reads(refs: list) -> None:
    (c,) = extract_claims("[1] Members paid four shillings (Harrow 2001, 4).", refs)
    assert c.citation_key == "harrow 2001, 4"


def test_unmarked_sentences_are_classified_by_their_content(refs: list) -> None:
    text = (
        "Small halls kept their own books. "
        "The hall opened in 1923. "
        "Okafor argues that lamps mattered. "
        "Members paid four shillings (Harrow 2001, 4). "
        "That is the point of this note."
    )
    kinds = {c.claim_text: c.claim_kind for c in extract_claims(text, refs)}
    assert kinds["Small halls kept their own books."] == "own-argument"
    assert kinds["The hall opened in 1923."] == "uncited-factual"
    assert kinds["Okafor argues that lamps mattered."] == "uncited-factual"
    assert kinds["Members paid four shillings (Harrow 2001, 4)."] == "cited"
    assert kinds["That is the point of this note."] == "own-argument"


# --- footnote style ---------------------------------------------------------------------------


def test_footnotes_resolve_to_entries_with_their_locators_and_ibid(refs: list) -> None:
    by_marker = {c.marker: c for c in extract_claims(CHICAGO_DRAFT, refs)}
    assert [by_marker[n].source_key for n in (1, 2, 3, 4, 5)] == [
        "harrow2001",
        "harrow2001",  # Ibid.
        "okafor2015",
        "okafor2018",  # a short note: author and a title word tell the two Okafors apart
        "lindqvist2010",
    ]
    assert [by_marker[n].locator.value for n in (1, 2, 3, 4, 5) if by_marker[n].locator] == [
        "4", "5", "103", "12", "31",
    ]  # fmt: skip
    assert by_marker[1].citation_key == "^1"


def test_an_editor_named_in_a_chapter_note_does_not_make_the_note_theirs(refs: list) -> None:
    by_marker = {c.marker: c for c in extract_claims(CHICAGO_DRAFT, refs)}
    assert by_marker[3].source_key == "okafor2015"  # the note names Harrow as editor


def test_ibid_with_nothing_before_it_is_a_problem(refs: list) -> None:
    draft = "[1] Halls were lit by hand.[^1]\n\n## Notes\n\n[^1]: Ibid., 4.\n"
    (c,) = extract_claims(draft, refs)
    assert c.source_key is None
    assert any("Ibid." in p for p in c.problems)


# --- KH-49: a claim about a primary work needs a locator in that work --------------------------


def test_a_claim_with_a_timecode_locator_is_typed_primary_work(refs: list) -> None:
    (c,) = extract_claims("[1] The lamp fails in the second reel (Harrow 2001, 00:12:30).", refs)
    assert c.claim_kind == "primary-work"
    assert c.locator is not None and c.locator.type == "timecode"


def test_a_declared_primary_work_without_a_locator_is_reported(refs: list) -> None:
    (c,) = extract_claims(
        "[1] The screen is a bedsheet (Harrow 2001).", refs, primary={"harrow2001"}
    )
    assert c.claim_kind == "primary-work"
    assert c.locator is None
    assert any("locator in the work" in p for p in c.problems)


def test_a_plain_source_without_a_locator_is_reported_too(refs: list) -> None:
    (c,) = extract_claims("[1] Members paid four shillings (Harrow 2001).", refs)
    assert c.claim_kind == "cited"
    assert c.locator is None
    assert any("no locator" in p for p in c.problems)
