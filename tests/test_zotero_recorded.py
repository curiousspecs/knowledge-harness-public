"""KH-55: the `zotero` adapter against responses recorded once from public Zotero group
libraries (fixtures/zotero-01), with no API key. Every test runs on replay: no socket is
opened, and a request with no recording is an error.

Expected values are read from the recorded bodies by this file's own small reader, not by
the adapter, so the adapter is checked against the API's real shape.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from cc_rig import Sleeper, no_network  # noqa: F401

from knowledgeharness.refsource import FileLocation, Reference
from knowledgeharness.refsource.zotero import ZoteroError, ZoteroSource
from knowledgeharness.refsource.zotero_http import ReplayZoteroTransport

pytestmark = pytest.mark.usefixtures("no_network")

ROOT = Path(__file__).resolve().parents[1] / "fixtures" / "zotero-01" / "input" / "recordings"
HOST = ROOT / "api.zotero.org"
COLLECTION = "EFDH23BX"  # 'Libraries and DH' in public group 30: eleven top-level items


def recordings() -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(HOST.glob("*.json"))]


def recorded(fragment: str) -> dict[str, Any]:
    found = [r for r in recordings() if fragment in r["url"]]
    assert len(found) == 1, f"{fragment}: {len(found)} recordings"
    return found[0]


def recorded_items() -> list[dict[str, Any]]:
    body = json.loads(recorded(f"/groups/30/collections/{COLLECTION}/items/top")["body"])
    assert isinstance(body, list)
    return body


def source(library: str = "groups/30", collection: str | None = COLLECTION) -> ZoteroSource:
    return ZoteroSource(
        library, ReplayZoteroTransport(ROOT), collection=collection, sleep=Sleeper()
    )


def test_the_recordings_are_from_public_libraries_with_no_key_and_hold_no_personal_data() -> None:
    recs = recordings()
    assert len(recs) >= 6
    for rec in recs:
        assert rec["url"].startswith("https://api.zotero.org/")
        assert "key=" not in rec["url"].lower().replace("itemkey=", "")
        assert not any(h.lower() in ("zotero-api-key", "authorization") for h in rec["headers"])
        assert rec["status"] in (200, 404)
        text = rec["body"]
        assert "createdByUser" not in text and "lastModifiedByUser" not in text
        assert "abstractNote" not in text or '"abstractNote": ""' in text


def test_the_listing_reads_every_recorded_item() -> None:
    raw = recorded_items()
    total = int(recorded(f"/collections/{COLLECTION}/items/top")["headers"]["total-results"])
    refs = source().list_items()
    assert len(raw) == total == 11
    assert len(refs) == 11
    assert {r.key for r in refs} == {i["data"].get("citationKey") or i["key"] for i in raw}


def test_every_item_is_read_as_its_recorded_data_says() -> None:
    by_key = {r.key: r for r in source().list_items()}
    for item in recorded_items():
        data = item["data"]
        ref = by_key[data.get("citationKey") or data["key"]]
        assert ref.title == data["title"]
        year = re.search(r"\b(\d{4})\b", data.get("date", ""))
        assert ref.year == (year.group(1) if year else None)
        assert [p.family for p in ref.authors] == [
            c.get("lastName") or c.get("name", "")
            for c in data.get("creators", [])
            if c["creatorType"] == "author"
        ]
        doi = (data.get("DOI") or "").strip().lower()
        assert ref.doi == (doi or None)


def test_spot_checks_on_four_items_by_hand() -> None:
    refs = {r.key: r for r in source().list_items()}
    article = refs["chen_aibased_2026"]
    assert (article.item_type, article.year, article.doi) == ("article", "2026", "10/hcq3nf")
    assert (article.container, article.volume, article.issue) == (
        "Discover Artificial Intelligence", "6", "1",
    )  # fmt: skip
    assert [p.family for p in article.authors] == ["Chen", "Wu", "Zhang", "Wang", "Mo"]
    skunks = refs["nowviskie_skunks_2013"]
    assert (skunks.year, skunks.pages, skunks.doi) == (
        "2013",
        "53-66",
        "10.1080/01930826.2013.756698",
    )
    book = refs["estes_am_2005"]
    assert (book.item_type, book.isbn, book.year) == ("book", "978-0-8078-2929-5", "2005")
    assert refs["kamposiori_role_2017"].item_type == "report"
    assert refs["posner_digital_2011"].item_type == "other"  # a blog post


def test_get_by_citation_key_doi_and_zotero_key_agree() -> None:
    src = source()
    by_key = src.get("nowviskie_skunks_2013")
    assert by_key is not None
    assert src.get("https://doi.org/10.1080/01930826.2013.756698") == by_key
    assert src.get("DOI:10.1080/01930826.2013.756698") == by_key
    assert src.get("C64IGQ9T") == by_key  # the one direct request


def test_an_unknown_zotero_key_is_none_from_a_recorded_404() -> None:
    assert source().get("ZZZZZZZZ") is None


def test_a_request_with_no_recording_is_an_error_not_an_empty_answer() -> None:
    with pytest.raises(ZoteroError, match="no recording"):
        source(collection="NOSUCHKY").list_items()


def test_locate_on_a_real_item_with_only_web_links_has_no_file() -> None:
    assert source().locate("estes_am_2005") == FileLocation(file=None, text=None)


def test_a_second_library_lists_one_item_with_a_note_child() -> None:
    src = source("groups/20", collection=None)
    refs = src.list_items()
    assert [r.key for r in refs] == ["GSITPM7R"]
    assert refs[0].item_type == "chapter" and refs[0].year == "2008"
    assert src.locate("GSITPM7R") == FileLocation(None, None)


def test_the_replay_never_sends_a_write() -> None:
    src = source()
    src.list_items()
    from knowledgeharness.refsource.zotero_http import ZoteroTransportError

    with pytest.raises(ZoteroTransportError, match="replay"):
        ReplayZoteroTransport(ROOT).send(
            "POST", "https://api.zotero.org/groups/30/items", {}, b"[]"
        )


def test_references_are_the_port_type() -> None:
    assert all(isinstance(r, Reference) for r in source().list_items())
