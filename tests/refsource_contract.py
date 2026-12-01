"""The Reference Source port's contract tests (KH-55).

Every adapter must pass `ReferenceSourceContract`: subclass it and give `make_source`.
The same four references are rendered as a BibTeX export and as a CSL-JSON export; each
adapter must read both to the same `Reference` objects.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from knowledgeharness.refsource import FileLocation, Person, Reference, ReferenceSource

BIBTEX = r"""% a comment line
@comment{ignored}
@string{jt = "Journal of Things"}

@article{smith2019,
  author  = {Smith, Jane and Doe, John},
  title   = {A Study of {DNA} Things: With a Subtitle},
  journal = {Journal of Things},
  year    = {2019},
  volume  = {4},
  number  = {2},
  pages   = {10--20},
  doi     = {10.1234/ABC.5},
  file    = {Sources/Smith - 2019 - A Study.pdf}
}

@book{muller2001,
  author    = {M{\"u}ller, Hans},
  title     = "Der Film",
  publisher = {Verlag Eins},
  year      = 2001,
  isbn      = {9780000000002}
}

@incollection{lee2015,
  author    = {Kim Lee},
  title     = {Projector Lamps},
  booktitle = {Essays on Film},
  publisher = {Press Two},
  year      = {2015},
  pages     = {45--68}
}

@article{etal2020,
  author  = {Adams, Ann and others},
  title   = {Many Hands},
  journal = {Journal of Things},
  year    = {2020}
}
"""

CSL_JSON = [
    {
        "id": "smith2019",
        "type": "article-journal",
        "title": "A Study of DNA Things: With a Subtitle",
        "author": [{"family": "Smith", "given": "Jane"}, {"family": "Doe", "given": "John"}],
        "issued": {"date-parts": [[2019]]},
        "container-title": "Journal of Things",
        "volume": "4",
        "issue": "2",
        "page": "10-20",
        "DOI": "10.1234/ABC.5",
    },
    {
        "id": "muller2001",
        "type": "book",
        "title": "Der Film",
        "author": [{"family": "Müller", "given": "Hans"}],
        "issued": {"date-parts": [[2001]]},
        "publisher": "Verlag Eins",
        "ISBN": "9780000000002",
    },
    {
        "id": "lee2015",
        "type": "chapter",
        "title": "Projector Lamps",
        "author": [{"family": "Lee", "given": "Kim"}],
        "issued": {"date-parts": [[2015]]},
        "container-title": "Essays on Film",
        "publisher": "Press Two",
        "page": "45-68",
    },
    {
        "id": "etal2020",
        "type": "article-journal",
        "title": "Many Hands",
        "author": [{"family": "Adams", "given": "Ann"}, {"literal": "others"}],
        "issued": {"date-parts": [[2020]]},
        "container-title": "Journal of Things",
    },
]

EXPECTED = [
    Reference(
        key="smith2019",
        item_type="article",
        title="A Study of DNA Things: With a Subtitle",
        authors=(Person("Smith", "Jane"), Person("Doe", "John")),
        year="2019",
        container="Journal of Things",
        doi="10.1234/abc.5",
        volume="4",
        issue="2",
        pages="10-20",
    ),
    Reference(
        key="muller2001",
        item_type="book",
        title="Der Film",
        authors=(Person("Müller", "Hans"),),
        year="2001",
        publisher="Verlag Eins",
        isbn="9780000000002",
    ),
    Reference(
        key="lee2015",
        item_type="chapter",
        title="Projector Lamps",
        authors=(Person("Lee", "Kim"),),
        year="2015",
        container="Essays on Film",
        publisher="Press Two",
        pages="45-68",
    ),
    Reference(
        key="etal2020",
        item_type="article",
        title="Many Hands",
        authors=(Person("Adams", "Ann"),),
        year="2020",
        container="Journal of Things",
        et_al=True,
    ),
]

WRITE_VERBS = re.compile(
    r"^(add|create|update|delete|remove|trash|move|write|save|set|put|post|attach|import|sync)",
    re.IGNORECASE,
)


def write_exports(tmp_path: Path) -> dict[str, Path]:
    bib = tmp_path / "export.bib"
    bib.write_text(BIBTEX, encoding="utf-8", newline="\n")
    js = tmp_path / "export.json"
    js.write_text(json.dumps(CSL_JSON, ensure_ascii=False), encoding="utf-8", newline="\n")
    return {"bibtex": bib, "csl-json": js}


class ReferenceSourceContract:
    """Subclass and implement `make_source`; pytest collects the tests on the subclass."""

    def make_source(self, tmp_path: Path) -> ReferenceSource:  # pragma: no cover - abstract
        raise NotImplementedError

    @pytest.fixture
    def source(self, tmp_path: Path) -> ReferenceSource:
        return self.make_source(tmp_path)

    def test_has_a_name(self, source: ReferenceSource) -> None:
        assert isinstance(source.name, str) and source.name

    def test_list_items_in_export_order(self, source: ReferenceSource) -> None:
        assert [r.key for r in source.list_items()] == [r.key for r in EXPECTED]

    def test_items_are_read_as_expected(self, source: ReferenceSource) -> None:
        assert source.list_items() == EXPECTED

    def test_listing_twice_gives_the_same_items(self, source: ReferenceSource) -> None:
        assert source.list_items() == source.list_items()

    def test_get_by_key(self, source: ReferenceSource) -> None:
        assert source.get("lee2015") == EXPECTED[2]

    @pytest.mark.parametrize(
        "spelling",
        [
            "10.1234/abc.5",
            "10.1234/ABC.5",
            "https://doi.org/10.1234/abc.5",
            "http://dx.doi.org/10.1234/ABC.5",
            "doi:10.1234/abc.5",
            " 10.1234/abc.5 ",
        ],
    )
    def test_get_by_doi_in_any_spelling(self, source: ReferenceSource, spelling: str) -> None:
        got = source.get(spelling)
        assert got is not None and got.key == "smith2019"

    def test_get_unknown_is_none_not_an_error(self, source: ReferenceSource) -> None:
        assert source.get("nobody1900") is None
        assert source.get("10.9999/none") is None

    def test_locate_returns_a_file_location(self, source: ReferenceSource) -> None:
        loc = source.locate("lee2015")
        assert isinstance(loc, FileLocation)
        assert loc.file is None and loc.text is None

    def test_locate_unknown_key_is_a_key_error(self, source: ReferenceSource) -> None:
        with pytest.raises(KeyError):
            source.locate("nobody1900")

    def test_no_adapter_exposes_a_write(self, source: ReferenceSource) -> None:
        names = [n for n in dir(source) if not n.startswith("_")]
        assert not [n for n in names if WRITE_VERBS.match(n)], names
        assert {"list_items", "get", "locate"} <= set(names)

    def test_references_are_immutable(self, source: ReferenceSource) -> None:
        ref: Any = source.list_items()[0]
        with pytest.raises((AttributeError, TypeError)):
            ref.title = "changed"
