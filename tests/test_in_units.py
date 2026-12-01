"""Ingestion gates, one at a time (increment I1): refusal by content, identity, names, dedup
thresholds and the keeper measure, text-layer bands, the page-delimited sidecar, and the
library check (a planted holding is found before a create is made).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from cc_rig import no_network  # noqa: F401
from in_rig import (
    EXACT_COPY,
    KEEPER_PAIR_EXACT,
    NEAR_COPY,
    NEAR_KEEPER,
    REFUSAL,
    TEXT_LAYER,
    copy_into,
    deposit_file,
    library_item,
    make_world,
)

from knowledgeharness.clock import FixedClock
from knowledgeharness.ingest import ingest_deposit
from knowledgeharness.ingest.dedup import (
    DUPLICATE,
    POSSIBLE,
    classify_pair,
    jaccard,
    keeper_of,
)
from knowledgeharness.ingest.extract import delimiter_problem, sidecar_text
from knowledgeharness.ingest.front import FrontMatter, read_front_matter
from knowledgeharness.ingest.identity import check_identity
from knowledgeharness.ingest.names import NameClaim, normalise_name, parse_name, path_problem
from knowledgeharness.ingest.pdfdoc import image_only, load_document, text_layer
from knowledgeharness.ingest.refusal import refusal_reason

pytestmark = pytest.mark.usefixtures("no_network")


# -- refusal: by content, never by name or label (KH-53) ------------------------------------------


def test_the_refusal_page_is_refused_by_what_it_says() -> None:
    reason = refusal_reason(load_document(deposit_file(REFUSAL)))
    assert reason is not None and "script" in reason


def test_a_refusal_under_a_work_like_name_is_still_refused(tmp_path: Path) -> None:
    dest = copy_into(deposit_file(REFUSAL), tmp_path, "Smith - 2020 - A Real Title.pdf")
    assert refusal_reason(load_document(dest)) is not None


def test_a_real_article_named_like_a_capture_is_not_refused(tmp_path: Path) -> None:
    dest = copy_into(deposit_file(KEEPER_PAIR_EXACT), tmp_path, "fetch_result.pdf")
    assert refusal_reason(load_document(dest)) is None


def test_an_empty_file_is_refused(tmp_path: Path) -> None:
    empty = tmp_path / "Nobody - 2020 - Nothing.pdf"
    empty.write_bytes(b"")
    reason = refusal_reason(load_document(empty))
    assert reason is not None and "empty" in reason


def test_a_file_that_is_not_a_pdf_is_refused_not_crashed_on(tmp_path: Path) -> None:
    junk = tmp_path / "Nobody - 2020 - Junk.pdf"
    junk.write_bytes(b"<html>login required</html>")
    reason = refusal_reason(load_document(junk))
    assert reason is not None


# -- identity (step 4) ----------------------------------------------------------------------------


def test_identity_verified_when_name_and_front_matter_agree() -> None:
    doc = load_document(deposit_file(TEXT_LAYER))
    ident = check_identity(doc, read_front_matter(doc))
    assert ident.verdict == "VERIFIED", ident.reasons


def test_identity_unverifiable_when_the_file_has_no_front_matter() -> None:
    doc = load_document(deposit_file(NEAR_COPY))
    front = read_front_matter(doc)
    assert front.empty
    assert check_identity(doc, front).verdict == "UNVERIFIABLE"


def test_identity_mismatch_names_each_disagreement(tmp_path: Path) -> None:
    from in_rig import MISNAMED

    doc = load_document(deposit_file(MISNAMED))
    ident = check_identity(doc, read_front_matter(doc))
    assert ident.verdict == "MISMATCH"
    assert len(ident.reasons) >= 3  # author, year, title, DOI


def test_front_matter_is_read_from_the_first_page() -> None:
    front = read_front_matter(load_document(deposit_file(TEXT_LAYER)))
    assert front.title == "Lamp Oil and Licences: Paying for the Evening"
    assert front.authors == ("Lindgren", "Abara")
    assert front.year == "2021"
    assert front.doi == "10.99999/hae.2021.7.2.40"
    assert front.venue and front.venue.startswith("Annals of Amateur Exhibition")


def test_front_matter_of_an_epub_is_its_package_metadata() -> None:
    from in_rig import EPUB

    front = read_front_matter(load_document(deposit_file(EPUB)))
    assert (front.title, front.authors, front.year) == (
        "A Short Account of the Kinema Club",
        ("Oyelaran",),
        "2008",
    )


def test_a_date_mismatch_alone_is_a_mismatch() -> None:
    claim = NameClaim(("Lee",), "2015", "A Title", None)
    from knowledgeharness.ingest.identity import identity_verdict

    verdict, why = identity_verdict(
        claim, FrontMatter("A Title", ("Lee",), "2016", None, None, "text")
    )
    assert verdict == "MISMATCH" and "2016" in why[0]


# -- names (step 6) -------------------------------------------------------------------------------


def test_name_form_is_author_year_title_and_identifier() -> None:
    name = normalise_name(("Lindgren", "Abara"), "2021", "Lamp Oil and Licences: Paying",
                          "10.99999/hae.2021.7.2.40", "pdf")  # fmt: skip
    assert name == "Lindgren-Abara - 2021 - Lamp Oil and Licences [10.99999_hae.2021.7.2.40].pdf"
    assert parse_name(name) == NameClaim(
        ("Lindgren", "Abara"), "2021", "Lamp Oil and Licences", "10.99999_hae.2021.7.2.40"
    )


def test_name_without_identifier_has_no_bracket_and_strips_illegal_characters() -> None:
    assert (
        normalise_name(("Ostrander",), "2013", 'Door "Counts": at *Parish*?', None, "pdf")
        == "Ostrander - 2013 - Door Counts.pdf"
    )


def test_a_path_of_255_characters_is_held_not_truncated(tmp_path: Path) -> None:
    folder = tmp_path / ("d" * 100)
    room = 254 - len(str(folder)) - 1 - len(".pdf")  # the longest stem that still fits
    assert path_problem(folder, "x" * room + ".pdf") is None
    problem = path_problem(folder, "y" * (room + 1) + ".pdf")
    assert problem and "255" in problem


# -- dedup thresholds and the keeper measure (step 3) --------------------------------------------


def test_jaccard_is_over_word_token_sets() -> None:
    assert jaccard(
        frozenset(["a", "b", "c", "d"]), frozenset(["a", "b", "c", "e"])
    ) == pytest.approx(0.6)
    assert jaccard(frozenset(), frozenset()) == 0.0


def test_the_near_copy_is_above_the_duplicate_threshold_and_the_better_copy_wins() -> None:
    a, b = load_document(deposit_file(NEAR_KEEPER)), load_document(deposit_file(NEAR_COPY))
    verdict = classify_pair(a, read_front_matter(a), b, read_front_matter(b))
    assert verdict.kind == DUPLICATE and verdict.jaccard >= 0.80
    keeper, other, reasons = keeper_of(a, b)
    assert (keeper.name, other.name) == (NEAR_KEEPER, NEAR_COPY)
    assert reasons and "6 pages" in reasons[0]


def test_an_image_only_pdf_with_no_match_is_possible_never_new() -> None:
    from in_rig import IMAGE_ONLY

    a, b = load_document(deposit_file(IMAGE_ONLY)), load_document(deposit_file(NEAR_KEEPER))
    verdict = classify_pair(a, read_front_matter(a), b, read_front_matter(b))
    assert verdict.kind == POSSIBLE


def test_a_content_match_is_author_gated() -> None:
    """The same text under a different author is not a duplicate (the gate fails the match)."""
    a, b = load_document(deposit_file(NEAR_KEEPER)), load_document(deposit_file(NEAR_COPY))
    fa = read_front_matter(a)
    other_author = FrontMatter(fa.title, ("Someone-Else",), fa.year, None, None, "text")
    near = classify_pair(
        a, other_author, b, FrontMatter(None, ("Zzzzz",), None, None, None, "text")
    )
    assert near.kind != DUPLICATE
    assert near.jaccard >= 0.80  # the text matched; the author did not


def test_exact_bytes_are_an_exact_duplicate_whatever_the_name() -> None:
    a, b = load_document(deposit_file(KEEPER_PAIR_EXACT)), load_document(deposit_file(EXACT_COPY))
    assert classify_pair(a, read_front_matter(a), b, read_front_matter(b)).kind == "EXACT"
    assert keeper_of(a, b)[0].name == KEEPER_PAIR_EXACT  # the copy suffix loses


# -- the text layer (step 4) and the sidecar (step 14) ----------------------------------------


@pytest.mark.parametrize(
    ("pages", "band"),
    [
        (["x" * 30] * 20, "FULL"),
        (["x" * 30] * 18 + ["x" * 5] * 2, "NEAR-FULL"),  # 90 %
        (["x" * 30] * 10 + ["x" * 5] * 10, "partial, 50%"),
        (["", "", ""], "NONE"),
    ],
)
def test_text_layer_bands(pages: list[str], band: str) -> None:
    assert text_layer(pages).band == band


def test_image_only_means_every_page_lacks_text_and_the_file_has_images() -> None:
    from in_rig import IMAGE_ONLY

    assert image_only(load_document(deposit_file(IMAGE_ONLY)))
    assert not image_only(load_document(deposit_file(TEXT_LAYER)))


def test_sidecar_text_has_one_delimiter_per_page() -> None:
    text = sidecar_text(["one", "two", "three"])
    assert text.count("===== PAGE ") == 3
    assert delimiter_problem(text, 3) is None
    assert "2" in (delimiter_problem(text, 4) or "")
    assert delimiter_problem(text.replace("===== PAGE 2 =====", "===== PAGE 3 ====="), 3)


# -- the library is checked first (KH-47) -------------------------------------------------------


def test_a_work_the_library_already_holds_is_not_created_again(
    tmp_path: Path, clock: FixedClock
) -> None:
    held = library_item(
        "HELD0001",
        title="Door Counts at Parish Film Evenings",
        DOI="10.99999/hae.2013.2.1.15",
        date="2013",
        creators=[{"creatorType": "author", "firstName": "Maren", "lastName": "Ostrander"}],
    )
    world = make_world(tmp_path, clock, library=[held])
    from knowledgeharness.ingest.holdings import load_holdings

    world.env.holdings = load_holdings(world.env)
    result = ingest_deposit(world.deposit, world.env)
    item = result.items[KEEPER_PAIR_EXACT]
    assert item.disposition == "DUPLICATE-HELD" and item.duplicate_of == "HELD0001"
    assert next(r for r in world.fake.requests if r.method == "POST").json[0]["title"] != (
        "Door Counts at Parish Film Evenings"
    )


def test_with_nothing_planted_the_same_work_is_created(tmp_path: Path, clock: FixedClock) -> None:
    """The control for the test above: the check finds the plant, not everything."""
    world = make_world(tmp_path, clock)
    from knowledgeharness.ingest.holdings import load_holdings

    world.env.holdings = load_holdings(world.env)
    result = ingest_deposit(world.deposit, world.env)
    assert result.items[KEEPER_PAIR_EXACT].disposition == "INGESTED"
    assert world.env.holdings is not None and world.env.holdings.lookup is not None


def test_a_name_too_long_to_shelve_is_held_not_truncated(tmp_path: Path, clock: FixedClock) -> None:
    folder = tmp_path / "longdeposit"
    copy_into(deposit_file(KEEPER_PAIR_EXACT), folder)
    # the sources tree is deep enough that no normalised name can fit under 255 characters
    deep = tmp_path / ("s" * 120) / ("t" * 120)
    world = make_world(tmp_path, clock, deposit=folder, sources=deep)
    result = ingest_deposit(folder, world.env)
    item = result.items[KEEPER_PAIR_EXACT]
    assert item.disposition == "HELD-NAME" and "255" in item.reasons[0]
    assert not list(deep.rglob("*.pdf")) and item.record_key is None
