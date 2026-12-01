# ruff: noqa: E501
"""KH-47: the owner's own holdings are searched before any "not found".

The table here is built in the test, in the shape of the owner's identifier index (three
`#` header lines, a column row, tab-separated rows). The item planted for the positive
control and the look-alike rows are invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from knowledgeharness.refsource import HoldingsError, HoldingsIndex, Person, Reference

COLUMNS = [
    "key", "itemType", "title", "creators", "date", "DOI", "ISBN", "arXiv", "url",
    "title_normalised", "collections", "attachments", "extra",
]  # fmt: skip


def row(key: str, kind: str, title: str, creators: str, date: str, doi: str = "", **kw: str) -> str:
    cells = dict.fromkeys(COLUMNS, "")
    cells.update(
        key=key, itemType=kind, title=title, creators=creators, date=date, DOI=doi,
        title_normalised=title.lower(), attachments=kw.get("attachments", ""),
        extra=kw.get("extra", ""),
    )  # fmt: skip
    return "\t".join(cells[c] for c in COLUMNS)


def table(tmp_path: Path, rows: list[str], *, built: str = "2026-11-15T09:00:00-05:00") -> Path:
    p = tmp_path / "HOLDINGS_IDENTIFIERS.tsv"
    lines = [
        "# HOLDINGS_IDENTIFIERS (synthetic)",
        f"# built: {built}",
        "# last-modified-version: 7",
        "\t".join(COLUMNS),
        *rows,
    ]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return p


def ref(title: str, family: str, year: str, doi: str | None = None, **kw: str) -> Reference:
    return Reference(
        key="k", item_type=kw.get("item_type", "article"), title=title,
        authors=(Person(family, "X"),), year=year, doi=doi,
    )  # fmt: skip


ROWS = [
    row("PLANTED1", "journalArticle", "Weather Lore of the Estuary Towns", "Alder, Beth", "2017",
        attachments="Sources/Alder - 2017.pdf"),
    row("DOIROW01", "journalArticle", "A Totally Different Title", "Birch, Cal", "2012", "10.99999/x.1"),
    row("BORROWED", "journalArticle", "Reels in the Post", "Cedar, Dee", "2014", extra="No file by design: BORROWED"),
    row("DECOY001", "journalArticle", "Weather Lore of the Hills", "Alder, Beth", "2004"),
    row("DECOY002", "journalArticle", "Weather Lore of the Estuary Towns: A Note", "Elm, Fay", "2021"),
    row("VOLUME01", "book", "Essays on the Weather", "Alder, Beth (editor)", "2017"),
    row("EDITORED", "bookSection", "Chapter in Volume", "Fir, Gus; Alder, Beth (editor)", "2016"),
]  # fmt: skip


@pytest.fixture
def holdings(tmp_path: Path) -> HoldingsIndex:
    return HoldingsIndex.load(table(tmp_path, ROWS))


def test_the_table_header_is_read(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(ref("Nothing Like Any Held Title", "Zed", "1999"))
    assert res.searched is True
    assert res.index_date == "2026-11-15T09:00:00-05:00"
    assert res.hit is None


def test_a_planted_item_is_found_by_title_and_author(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(ref("Weather Lore of the Estuary Towns", "Alder", "2017"))
    assert res.hit is not None
    assert (res.hit.key, res.hit.year, res.hit.via) == ("PLANTED1", "2017", "title")
    assert res.hit.file == "Sources/Alder - 2017.pdf"


def test_title_case_accents_and_punctuation_do_not_hide_an_item(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(ref("weather lore of the estuary  towns.", "Älder", "2017"))
    assert res.hit is not None and res.hit.key == "PLANTED1"


def test_a_doi_finds_an_item_whatever_its_title(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(
        ref("Cited Under Another Title", "Birch", "2012", "https://doi.org/10.99999/X.1")
    )
    assert res.hit is not None and (res.hit.key, res.hit.via) == ("DOIROW01", "doi")


def test_look_alike_rows_are_not_accepted(holdings: HoldingsIndex) -> None:
    # same author and first words, other title and year
    assert holdings.lookup(ref("Weather Lore of the Plains", "Alder", "2004")).hit is None
    # same first words, other author
    assert holdings.lookup(ref("Weather Lore", "Elm", "2021")).hit is None
    # a cited chapter is not matched by the edited volume that contains it
    res = holdings.lookup(ref("Essays on the Weather", "Fir", "2017"))
    assert res.hit is None or res.hit.key != "VOLUME01"


def test_same_title_by_a_different_author_is_not_a_hit(holdings: HoldingsIndex) -> None:
    assert holdings.lookup(ref("Weather Lore of the Estuary Towns", "Quince", "2017")).hit is None


def test_a_held_item_with_no_file_is_still_held(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(ref("Reels in the Post", "Cedar", "2014"))
    assert res.hit is not None
    assert res.hit.key == "BORROWED"
    assert res.hit.file is None
    assert "BORROWED" in res.hit.extra


def test_editors_are_not_authors(holdings: HoldingsIndex) -> None:
    res = holdings.lookup(ref("Chapter in Volume", "Fir", "2016"))
    assert res.hit is not None and res.hit.key == "EDITORED"


def test_a_missing_table_is_an_error_not_an_empty_index(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        HoldingsIndex.load(tmp_path / "none.tsv")


def test_a_table_with_no_column_row_is_an_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.tsv"
    p.write_text("# only comments\n", encoding="utf-8")
    with pytest.raises(HoldingsError):
        HoldingsIndex.load(p)
    p.write_text("a\tb\nc\td\n", encoding="utf-8")
    with pytest.raises(HoldingsError, match="column"):
        HoldingsIndex.load(p)


def test_no_holdings_index_is_reported_as_not_searched() -> None:
    from knowledgeharness.refsource import NOT_SEARCHED

    assert NOT_SEARCHED.searched is False and NOT_SEARCHED.hit is None
