# ruff: noqa: RUF001
"""KH-02: normalisation and the field-by-field reason codes (no network, no model).

Rules are from docs/re/claim-integrity/FINDINGS.md section 4, steps 2 to 7.
"""

from __future__ import annotations

import pytest

from knowledgeharness.citations import compare
from knowledgeharness.citations.model import IndexRecord
from knowledgeharness.citations.text import (
    fold,
    normalise_doi,
    normalise_title,
    same_surname,
    title_similarity,
)
from knowledgeharness.refsource import Person


def rec(**kw: object) -> IndexRecord:
    base: dict[str, object] = {"index": "crossref", "title": "T", "year": 2018, "years": (2018,)}
    base.update(kw)
    return IndexRecord(**base)  # type: ignore[arg-type]


def codes(reasons: list[compare.Reason]) -> list[str]:
    return [r.code for r in reasons]


# -- normalisation --------------------------------------------------------------------------


def test_fold_removes_accents_and_case() -> None:
    assert fold("Porubčanská") == "porubcanska"
    assert fold("Müller") == "muller"
    assert fold("Æsop Straße") == "aesop strasse"


@pytest.mark.parametrize(
    "a,b",
    [
        ("Co-operation in Cinema", "Cooperation in Cinema"),
        ("The ESSAY of Müller", "the essay of Muller"),
        ("Ileal-lymphoid-nodular hyperplasia", "Ileal lymphoid nodular hyperplasia"),
        ("A <i>Study</i> of {DNA}", "A Study of DNA"),
        ("Cinema: A History", "Cinema - A History"),
        ("Memories  of\tPleasure", "Memories of Pleasure"),
        ("`Memories of Pleasure'", "‘Memories of Pleasure’"),
        ("1952–1972", "1952-1972"),
    ],
)
def test_titles_differing_only_in_form_normalise_alike(a: str, b: str) -> None:
    assert normalise_title(a) == normalise_title(b)
    assert title_similarity(a, b) == 1.0


def test_a_changed_content_word_does_not_normalise_alike() -> None:
    a = "Tram Lines and Ticket Lines: Public Transport and Cinema Attendance in Interwar Rotterdam"
    b = a.replace("Interwar", "Postwar")
    assert normalise_title(a) != normalise_title(b)
    assert 0.75 <= title_similarity(a, b) < 1.0


def test_unrelated_titles_are_far_apart() -> None:
    assert (
        title_similarity("The Silent Majority Screens", "Silent Screens in Provincial Weeklies")
        < 0.75
    )
    assert title_similarity("", "anything") == 0.0


@pytest.mark.parametrize(
    "raw,doi",
    [
        ("10.1234/ABC.5", "10.1234/abc.5"),
        ("https://doi.org/10.1234/ABC.5", "10.1234/abc.5"),
        ("http://dx.doi.org/10.1234/abc.5", "10.1234/abc.5"),
        ("doi:10.1234/abc.5", "10.1234/abc.5"),
        (" 10.1234/abc.5. ", "10.1234/abc.5"),
        ("10.1016/S0140-6736(97)11096-0", "10.1016/s0140-6736(97)11096-0"),
    ],
)
def test_doi_normalisation(raw: str, doi: str) -> None:
    assert normalise_doi(raw) == doi


def test_no_doi_stays_none() -> None:
    assert normalise_doi(None) is None
    assert normalise_doi("  ") is None


@pytest.mark.parametrize(
    "a,b",
    [
        ("Van Oort", "Oort"),
        ("Pafort-Overduin", "Pafort Overduin"),
        ("Treveri Gennari", "Gennari"),
        ("Porubčanská", "Porubcanska"),
        ("de la Cruz", "Cruz"),
    ],
)
def test_same_surname(a: str, b: str) -> None:
    assert same_surname(a, b) and same_surname(b, a)


def test_different_surnames() -> None:
    assert not same_surname("Dibbets", "Boter")
    assert not same_surname("Smith", "Smyth")


# -- year -----------------------------------------------------------------------------------


def test_year_equal_is_no_reason() -> None:
    assert compare.year_reasons("2018", rec()) == []


def test_no_cited_year_makes_no_claim() -> None:
    assert compare.year_reasons(None, rec()) == []


def test_a_wrong_year_is_a_flag_with_both_values() -> None:
    (r,) = compare.year_reasons("2017", rec(year=2018, years=(2018,)))
    assert (r.code, r.severity, r.index) == ("YEAR DIFFERS", "flag", "crossref")
    assert r.detail == {"cited": "2017", "found": "2018", "index": "crossref"}


def test_off_by_one_with_no_other_date_is_still_a_flag() -> None:
    (r,) = compare.year_reasons("2019", rec(year=2018, years=(2018,)))
    assert r.code == "YEAR DIFFERS"


def test_off_by_one_where_the_index_holds_both_dates_is_a_variant() -> None:
    (r,) = compare.year_reasons("2019", rec(year=2018, years=(2018, 2019)))
    assert (r.code, r.severity) == ("YEAR VARIANT", "info")
    (r,) = compare.year_reasons("2018", rec(year=2019, years=(2018, 2019)))
    assert (r.code, r.severity) == ("YEAR VARIANT", "info")


def test_two_years_apart_is_a_flag_even_when_the_index_holds_that_date() -> None:
    (r,) = compare.year_reasons("2018", rec(year=2020, years=(2018, 2020)))
    assert r.code == "YEAR DIFFERS"


def test_a_year_the_index_does_not_hold_is_a_flag() -> None:
    (r,) = compare.year_reasons("2010", rec(year=2018, years=(2018, 2019)))
    assert r.code == "YEAR DIFFERS"


def test_unparseable_cited_year_is_a_flag_not_a_pass() -> None:
    (r,) = compare.year_reasons("in press", rec())
    assert r.code == "YEAR DIFFERS"


# -- authors --------------------------------------------------------------------------------


def P(*names: str) -> tuple[Person, ...]:
    return tuple(Person(n.split(",")[0], n.split(",")[1] if "," in n else "") for n in names)


def test_same_authors_in_the_same_order_is_no_reason() -> None:
    assert (
        compare.author_reasons(
            P("Smith,J", "Doe,K"), False, rec(authors=P("Smith,Jane", "Doe,Kay"))
        )
        == []
    )


def test_a_replaced_surname_is_reported_as_missing_and_extra() -> None:
    (r,) = compare.author_reasons(
        P("Smith,J", "Dibbets,K"), False, rec(authors=P("Smith,J", "Boter,J"))
    )
    assert (r.code, r.severity) == ("AUTHOR DIFFERS", "flag")
    assert r.detail["missing"] == ["Boter"]
    assert r.detail["extra"] == ["Dibbets"]
    assert r.detail["reordered"] is False
    assert r.detail["cited"] == ["Smith", "Dibbets"] and r.detail["found"] == ["Smith", "Boter"]


def test_an_added_and_a_dropped_author_are_reported_separately() -> None:
    (added,) = compare.author_reasons(P("A,a", "B,b", "C,c"), False, rec(authors=P("A,a", "B,b")))
    assert added.detail["extra"] == ["C"] and added.detail["missing"] == []
    (dropped,) = compare.author_reasons(P("A,a"), False, rec(authors=P("A,a", "B,b")))
    assert dropped.detail["missing"] == ["B"] and dropped.detail["extra"] == []


def test_first_and_second_swapped_is_reordered() -> None:
    (r,) = compare.author_reasons(P("B,b", "A,a"), False, rec(authors=P("A,a", "B,b")))
    assert r.detail["reordered"] is True
    assert r.detail["missing"] == [] and r.detail["extra"] == []


def test_et_al_compares_only_the_names_given() -> None:
    found = rec(authors=P("A,a", "B,b", "C,c", "D,d"))
    assert compare.author_reasons(P("A,a"), True, found) == []
    assert compare.author_reasons(P("A,a", "B,b"), True, found) == []
    (r,) = compare.author_reasons(P("A,a", "Z,z"), True, found)
    assert r.detail["extra"] == ["Z"] and r.detail["missing"] == []


def test_et_al_with_a_wrong_first_author_is_flagged() -> None:
    (r,) = compare.author_reasons(P("Z,z"), True, rec(authors=P("A,a", "B,b")))
    assert r.code == "AUTHOR DIFFERS"


def test_particles_and_compound_surnames_match() -> None:
    cited = P("Van Oort,Thunnis", "Pafort-Overduin,Clara", "Treveri Gennari,Daniela")
    found = rec(authors=P("Oort,Thunnis van", "Pafort Overduin,Clara", "Gennari,Daniela Treveri"))
    assert compare.author_reasons(cited, False, found) == []


def test_no_cited_authors_makes_no_claim() -> None:
    assert compare.author_reasons((), False, rec(authors=P("A,a"))) == []


def test_an_index_record_with_no_authors_cannot_confirm_or_deny() -> None:
    assert compare.author_reasons(P("A,a"), False, rec(authors=())) == []


# -- title ----------------------------------------------------------------------------------


def test_title_differing_in_form_only_is_no_reason() -> None:
    assert (
        compare.title_reasons("Co-operation: a <i>Study</i>", rec(title="Cooperation - A Study"))
        == []
    )


def test_a_changed_content_word_is_a_flag_with_both_titles() -> None:
    cited = (
        "Tram Lines and Ticket Lines: Public Transport and Cinema Attendance in Interwar Rotterdam"
    )
    found = cited.replace("Interwar", "Postwar")
    (r,) = compare.title_reasons(cited, rec(title=found))
    assert (r.code, r.severity) == ("TITLE DIFFERS", "flag")
    assert r.detail == {"cited": cited, "found": found, "index": "crossref"}


def test_an_omitted_subtitle_is_information() -> None:
    (r,) = compare.title_reasons(
        "Writing Cinema Histories with Digital Databases: The Case of Cinema Context",
        rec(title="Writing Cinema Histories with Digital Databases"),
    )
    assert (r.code, r.severity) == ("TITLE DIFFERS", "info")
    assert r.detail["subtitle"] == "omitted"


def test_an_added_subtitle_is_information() -> None:
    (r,) = compare.title_reasons(
        "On the Prospect", rec(title="On the Prospect: Of Writing History")
    )
    assert (r.code, r.severity) == ("TITLE DIFFERS", "info")
    assert r.detail["subtitle"] == "added"


# -- venue ----------------------------------------------------------------------------------


def test_wrong_journal_is_a_flag() -> None:
    (r,) = compare.venue_reasons(
        "article", "Journal of Things", rec(container="Journal of Other Things")
    )
    assert (r.code, r.severity) == ("VENUE DIFFERS", "flag")


def test_venue_form_differences_are_not_reasons() -> None:
    assert compare.venue_reasons("article", "The Lancet", rec(container="Lancet")) == []
    assert compare.venue_reasons("article", "j. of things", rec(container="J. of Things")) == []


def test_venue_is_not_compared_when_either_side_has_none() -> None:
    assert compare.venue_reasons("article", None, rec(container="X")) == []
    assert compare.venue_reasons("article", "X", rec(container=None)) == []
    assert compare.venue_reasons("book", "Press", rec(container="Other")) == []


# -- DOI and the indexes against each other --------------------------------------------------


def test_a_doi_that_resolves_to_another_work_points_elsewhere() -> None:
    assert compare.doi_points_elsewhere(
        "Weather Lore of the Estuary Towns", rec(title="A Treatise on Carbon Arcs")
    )
    assert not compare.doi_points_elsewhere(
        "Weather Lore of the Estuary Towns", rec(title="Weather Lore of the Estuary Towns")
    )
    assert not compare.doi_points_elsewhere(
        "Writing Cinema Histories: The Case", rec(title="Writing Cinema Histories")
    )


def test_two_indexes_that_differ_on_year_are_reported_with_both_values() -> None:
    a = rec(index="crossref", year=2018, years=(2018,))
    b = rec(index="openalex", year=2019, years=(2019,))
    (r,) = compare.index_disagreements([a, b])
    assert (r.code, r.severity) == ("INDEXES DISAGREE", "flag")
    assert r.detail["field"] == "year"
    assert r.detail["values"] == {"crossref": 2018, "openalex": 2019}


def test_two_indexes_that_agree_are_quiet() -> None:
    a = rec(index="crossref", authors=P("A,a"))
    b = rec(index="openalex", authors=P("A,a"))
    assert compare.index_disagreements([a, b]) == []
    assert compare.index_disagreements([a]) == []


def test_two_indexes_that_differ_on_authors_are_reported() -> None:
    a = rec(index="crossref", authors=P("A,a", "B,b"))
    b = rec(index="openalex", authors=P("A,a", "C,c"))
    (r,) = compare.index_disagreements([a, b])
    assert r.detail["field"] == "authors"


def test_a_year_variant_between_indexes_is_not_a_disagreement() -> None:
    # Crossref reports the online year, OpenAlex the print year; each index holds both dates.
    a = rec(index="crossref", year=2018, years=(2018, 2019))
    b = rec(index="openalex", year=2019, years=(2018, 2019))
    assert compare.index_disagreements([a, b]) == []
