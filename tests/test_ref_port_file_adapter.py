# ruff: noqa: E501, RUF001, UP031
"""KH-55: the file adapter (BibTeX, CSL-JSON) passes the port contract and parses carefully."""

from __future__ import annotations

from pathlib import Path

import pytest
from refsource_contract import BIBTEX, EXPECTED, ReferenceSourceContract, write_exports

from knowledgeharness.refsource import FileLocation, FileSource, ReferenceFormatError


class TestBibtexAdapter(ReferenceSourceContract):
    def make_source(self, tmp_path: Path) -> FileSource:
        return FileSource(write_exports(tmp_path)["bibtex"])

    def test_locate_reads_the_file_field(self, tmp_path: Path) -> None:
        src = self.make_source(tmp_path)
        assert src.locate("smith2019") == FileLocation(
            file="Sources/Smith - 2019 - A Study.pdf", text=None
        )


class TestCslJsonAdapter(ReferenceSourceContract):
    def make_source(self, tmp_path: Path) -> FileSource:
        return FileSource(write_exports(tmp_path)["csl-json"])


def test_the_same_citations_read_the_same_through_both_exports(tmp_path: Path) -> None:
    exports = write_exports(tmp_path)
    bib = FileSource(exports["bibtex"]).list_items()
    js = FileSource(exports["csl-json"]).list_items()
    assert bib == js == EXPECTED


def test_the_adapter_never_writes(tmp_path: Path) -> None:
    exports = write_exports(tmp_path)
    before = {p: p.read_bytes() for p in exports.values()}
    src = FileSource(exports["bibtex"])
    src.list_items()
    src.get("smith2019")
    assert {p: p.read_bytes() for p in exports.values()} == before
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(p.name for p in exports.values())


@pytest.mark.parametrize(
    ("latex", "plain"),
    [
        (r"M{\"u}ller", "Müller"),
        (r"Porub{\v{c}}ansk{\'a}", "Porubčanská"),
        (r"Ter{\'e}zia", "Terézia"),
        (r"Stra{\ss}e", "Straße"),
        (r"{\o}stergaard", "østergaard"),
        (r"Fran\c{c}ois", "François"),
        (r"Caf\'e", "Café"),
        (r"R\&D", "R&D"),
    ],
)
def test_latex_accents_are_decoded(tmp_path: Path, latex: str, plain: str) -> None:
    p = tmp_path / "a.bib"
    p.write_text(
        "@article{k, author = {%s, A}, title = {T}, year = {2000}}\n" % latex, encoding="utf-8"
    )
    assert FileSource(p).list_items()[0].authors[0].family == plain


def _one(tmp_path: Path, body: str) -> FileSource:
    p = tmp_path / "x.bib"
    p.write_text(body, encoding="utf-8")
    return FileSource(p)


def test_author_forms(tmp_path: Path) -> None:
    src = _one(
        tmp_path,
        "@article{a, author = {Van Oort, Thunnis and Pafort-Overduin, Clara and Thunnis van Oort"
        " and {Corporate Body} and Ng, Ho and others}, title={T}, year={2018}}",
    )
    ref = src.list_items()[0]
    assert [(p.family, p.given) for p in ref.authors] == [
        ("Van Oort", "Thunnis"),
        ("Pafort-Overduin", "Clara"),
        ("van Oort", "Thunnis"),
        ("Corporate Body", ""),
        ("Ng", "Ho"),
    ]
    assert ref.et_al is True


def test_title_dashes_quotes_and_braces(tmp_path: Path) -> None:
    src = _one(
        tmp_path,
        "@article{a, title = {Cinema---and the {State}: A `Memory' of 1952--1972}, year = 2001}",
    )
    ref = src.list_items()[0]
    assert ref.title == "Cinema—and the State: A `Memory' of 1952–1972"
    assert ref.year == "2001"


def test_quoted_values_and_nested_braces(tmp_path: Path) -> None:
    src = _one(tmp_path, '@article{a, title = "Nested {{Braces}} {Here}", year = "1999"}')
    assert src.list_items()[0].title == "Nested Braces Here"


def test_entry_types_map_to_the_port_vocabulary(tmp_path: Path) -> None:
    src = _one(
        tmp_path,
        "@inbook{a, title={A}} @techreport{b, title={B}} @misc{c, title={C}} @phdthesis{d, title={D}}"
        " @inproceedings{e, title={E}}",
    )
    assert [r.item_type for r in src.list_items()] == [
        "chapter",
        "report",
        "other",
        "other",
        "other",
    ]


def test_percent_comments_and_string_entries_are_skipped(tmp_path: Path) -> None:
    items = FileSource(write_exports(tmp_path)["bibtex"]).list_items()
    assert len(items) == 4  # @comment and @string are not references


def test_unbalanced_brace_is_an_error_naming_the_line(tmp_path: Path) -> None:
    src = _one(tmp_path, "@article{a,\n  title = {Open,\n  year = {2000}\n")
    with pytest.raises(ReferenceFormatError) as exc:
        src.list_items()
    assert "line" in str(exc.value)


def test_duplicate_keys_are_an_error(tmp_path: Path) -> None:
    src = _one(tmp_path, "@article{a, title={One}} @article{a, title={Two}}")
    with pytest.raises(ReferenceFormatError, match="duplicate"):
        src.list_items()


def test_missing_file_and_bad_json_are_errors(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        FileSource(tmp_path / "none.bib").list_items()
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ReferenceFormatError):
        FileSource(bad).list_items()
    odd = tmp_path / "odd.txt"
    odd.write_text("x", encoding="utf-8")
    with pytest.raises(ReferenceFormatError, match="unsupported"):
        FileSource(odd).list_items()


def test_crlf_and_byte_order_mark_are_read(tmp_path: Path) -> None:
    p = tmp_path / "crlf.bib"
    p.write_bytes(b"\xef\xbb\xbf" + BIBTEX.replace("\n", "\r\n").encode("utf-8"))
    assert FileSource(p).list_items() == EXPECTED


def test_csl_json_may_be_a_wrapped_object(tmp_path: Path) -> None:
    import json

    from refsource_contract import CSL_JSON

    p = tmp_path / "wrapped.json"
    p.write_text(json.dumps({"items": CSL_JSON}), encoding="utf-8")
    assert FileSource(p).list_items() == EXPECTED
