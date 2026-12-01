"""KH-55: the `zotero` adapter passes the Reference Source port contract (on a Zotero-shaped
library in memory) and reads the Web API carefully: pagination, completeness, failures, key
handling, one request at a time. No socket is opened."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import pytest
from cc_rig import Sleeper, no_network  # noqa: F401
from refsource_contract import EXPECTED, ReferenceSourceContract
from zotero_world import FakeZotero, library_of, raw_item

from knowledgeharness.refsource import FileLocation, Reference
from knowledgeharness.refsource.zotero import ZoteroError, ZoteroSource
from knowledgeharness.refsource.zotero_http import ZoteroResponse, ZoteroTransportError

pytestmark = pytest.mark.usefixtures("no_network")


def make(fake: Any, **kw: Any) -> ZoteroSource:
    kw.setdefault("sleep", Sleeper())
    return ZoteroSource("groups/30", fake, **kw)


class TestZoteroAdapter(ReferenceSourceContract):
    def make_source(self, tmp_path: Path) -> ZoteroSource:
        return make(library_of(EXPECTED))


# -- the port's vocabulary -----------------------------------------------------------------


def test_name_is_zotero() -> None:
    assert make(FakeZotero()).name == "zotero"


def test_listing_reads_only_and_never_sends_a_write() -> None:
    fake = library_of(EXPECTED)
    src = make(fake)
    src.list_items()
    src.get("lee2015")
    src.get("10.1234/abc.5")
    src.locate("lee2015")
    assert fake.writes() == []
    assert {r.method for r in fake.requests} == {"GET"}


def test_citation_key_is_the_reference_key_and_the_zotero_key_is_the_fallback() -> None:
    fake = FakeZotero()
    fake.add(raw_item("AAAA1111", "book", title="Has Key", citationKey="hask2001", date="2001"))
    fake.add(
        raw_item("BBBB2222", "book", title="Key In Extra", extra="Citation Key: extra2002\nx: y")
    )
    fake.add(raw_item("CCCC3333", "book", title="No Key"))
    assert [r.key for r in make(fake).list_items()] == ["hask2001", "extra2002", "CCCC3333"]


def test_get_by_zotero_key_by_citation_key_and_by_doi() -> None:
    fake = library_of(EXPECTED)
    src = make(fake)
    by_zotero = src.get("ITEM0003")
    assert by_zotero is not None and by_zotero.key == "lee2015"
    assert src.get("lee2015") == by_zotero
    doi = src.get("https://doi.org/10.1234/ABC.5")
    assert doi is not None and doi.key == "smith2019"


def test_unknown_zotero_key_is_none_and_costs_one_request() -> None:
    fake = library_of(EXPECTED)
    src = make(fake)
    assert src.get("ZZZZZZZZ") is None
    assert [r.path.rsplit("/", 1)[-1] for r in fake.requests] == ["ZZZZZZZZ"]


def test_attachments_notes_and_trash_are_not_references() -> None:
    fake = library_of(EXPECTED[:1])
    fake.add(raw_item("NOTE0001", "note", note="<p>x</p>"))
    fake.add(raw_item("ATTA0001", "attachment", title="a.pdf", linkMode="linked_file"))
    fake.add(raw_item("GONE0001", "book", title="Trashed", deleted=1))
    src = make(fake)
    assert [r.key for r in src.list_items()] == ["smith2019"]
    assert src.get("NOTE0001") is None  # direct fetch of a non-reference
    assert src.get("ATTA0001") is None
    assert src.get("GONE0001") is None


def test_item_types_map_to_the_port_vocabulary() -> None:
    fake = FakeZotero()
    for i, kind in enumerate(
        ["journalArticle", "book", "bookSection", "report", "blogPost", "newspaperArticle"]
    ):
        fake.add(raw_item(f"TYPE000{i}", kind, title=kind))
    assert [r.item_type for r in make(fake).list_items()] == [
        "article", "book", "chapter", "report", "other", "other",
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("date", "year"),
    [("2013/1/1", "2013"), ("June 20, 2014", "2014"), ("2008-5-10", "2008"), ("1998", "1998"),
     ("", None), ("n.d.", None), ("forthcoming", None)],
)  # fmt: skip
def test_year_comes_from_the_date_field(date: str, year: str | None) -> None:
    fake = FakeZotero()
    fake.add(raw_item("DATE0001", "book", title="T", date=date))
    assert make(fake).list_items()[0].year == year


def test_creators_authors_only_single_field_names_and_et_al() -> None:
    fake = FakeZotero()
    fake.add(
        raw_item(
            "CREA0001",
            "book",
            title="T",
            creators=[
                {"creatorType": "author", "firstName": "Jane", "lastName": "Smith"},
                {"creatorType": "editor", "firstName": "Ed", "lastName": "Itor"},
                {"creatorType": "author", "name": "Corporate Body"},
                {"creatorType": "author", "name": "others"},
            ],
        )
    )
    ref = make(fake).list_items()[0]
    assert [(p.family, p.given) for p in ref.authors] == [("Smith", "Jane"), ("Corporate Body", "")]
    assert ref.et_al is True


def test_doi_from_the_field_or_from_extra_and_pages_dashes_are_normalised() -> None:
    fake = FakeZotero()
    fake.add(raw_item("DOI00001", "journalArticle", title="A", DOI="10.1000/XYZ.1", pages="10--20"))
    fake.add(raw_item("DOI00002", "book", title="B", extra="DOI: https://doi.org/10.1000/Q.2"))
    fake.add(raw_item("DOI00003", "journalArticle", title="C", pages="5\u201310"))
    a, b, c = make(fake).list_items()
    assert (a.doi, a.pages, b.doi, c.pages) == ("10.1000/xyz.1", "10-20", "10.1000/q.2", "5-10")


def test_isbn_is_the_first_one_listed() -> None:
    fake = FakeZotero()
    fake.add(raw_item("ISBN0001", "book", title="T", ISBN="978-0-8078-2929-5 9780807829301"))
    assert make(fake).list_items()[0].isbn == "978-0-8078-2929-5"


# -- paging and completeness -----------------------------------------------------------------


def _many(n: int) -> FakeZotero:
    fake = FakeZotero()
    for i in range(n):
        fake.add(raw_item(f"ITEM{i:04d}", "book", title=f"Title {i}", citationKey=f"k{i}"))
    return fake


def test_listing_pages_through_the_whole_library_in_order() -> None:
    fake = _many(23)
    src = make(fake, page_size=10)
    assert [r.key for r in src.list_items()] == [f"k{i}" for i in range(23)]
    starts = [r.url.split("start=")[1].split("&")[0] for r in fake.gets()]
    assert starts == ["0", "10", "20"]
    assert all("limit=10" in r.url for r in fake.gets())


def test_a_listing_that_returns_fewer_items_than_the_library_reports_is_an_error() -> None:
    fake = _many(5)
    fake.total_override = 7  # the header promises 7; only 5 exist
    with pytest.raises(ZoteroError, match="incomplete"):
        make(fake, page_size=10).list_items()


def test_get_by_citation_key_needs_the_complete_listing() -> None:
    fake = _many(5)
    fake.total_override = 7
    with pytest.raises(ZoteroError):
        make(fake).get("k3")


def test_an_empty_library_is_an_empty_list() -> None:
    assert make(FakeZotero()).list_items() == []


def test_a_collection_scopes_the_listing_and_the_get() -> None:
    fake = library_of(EXPECTED)
    fake.add_collection("COLL0001", "Inbox")
    fake.items["ITEM0002"]["data"]["collections"] = ["COLL0001"]
    src = ZoteroSource("groups/30", fake, collection="COLL0001", sleep=Sleeper())
    assert [r.key for r in src.list_items()] == ["muller2001"]
    assert "/collections/COLL0001/items/top" in fake.gets()[0].url
    assert src.get("ITEM0001") is None  # in the library, not in the collection
    assert src.get("ITEM0002") is not None


# -- failures are never an empty answer ------------------------------------------------------


def test_a_private_library_is_an_error_naming_the_cause() -> None:
    fake = library_of(EXPECTED)
    fake.private = True
    with pytest.raises(ZoteroError, match="403"):
        make(fake).list_items()


@pytest.mark.parametrize("status", [500, 502])
def test_a_server_error_with_a_json_body_is_an_error_not_an_empty_list(status: int) -> None:
    fake = library_of(EXPECTED)
    fake.fail[("GET", "/groups/30/items/top")] = (status, b"[]")
    sleeper = Sleeper()
    with pytest.raises(ZoteroError, match=str(status)):
        make(fake, sleep=sleeper).list_items()
    assert len(fake.gets()) == 4  # bounded retries, then the cause


def test_an_empty_body_is_an_error() -> None:
    fake = library_of(EXPECTED)
    fake.fail[("GET", "/groups/30/items/top")] = (200, b"")
    with pytest.raises(ZoteroError, match="empty"):
        make(fake).list_items()


def test_a_dead_network_is_an_error_with_the_cause() -> None:
    class Dead:
        def get(self, url: str, headers: Any = None) -> ZoteroResponse:
            raise ZoteroTransportError("network unreachable (test)")

    with pytest.raises(ZoteroError, match="network unreachable"):
        ZoteroSource("groups/30", Dead(), sleep=Sleeper()).list_items()  # type: ignore[arg-type]


def test_rate_limit_answers_are_waited_out_then_retried() -> None:
    fake = library_of(EXPECTED)
    answers = [ZoteroResponse(429, {"retry-after": "7"}, b"Too many requests")]
    real = fake.get

    def flaky(url: str, headers: Any = None) -> ZoteroResponse:
        return answers.pop() if answers else real(url, headers)

    fake.get = flaky  # type: ignore[method-assign]
    sleeper = Sleeper()
    assert len(make(fake, sleep=sleeper).list_items()) == 4
    assert 7.0 in sleeper.waits


def test_a_backoff_header_on_a_good_answer_delays_the_next_request() -> None:
    fake = _many(4)
    real = fake.get

    def backing_off(url: str, headers: Any = None) -> ZoteroResponse:
        resp = real(url, headers)
        return ZoteroResponse(resp.status, {**resp.headers, "backoff": "5"}, resp.body)

    fake.get = backing_off  # type: ignore[method-assign]
    sleeper = Sleeper()
    make(fake, page_size=2, sleep=sleeper).list_items()
    assert 5.0 in sleeper.waits


def test_a_retry_after_longer_than_the_cap_is_an_error_not_a_long_wait() -> None:
    fake = library_of(EXPECTED)
    fake.fail[("GET", "/groups/30/items/top")] = (429, b"slow down")
    real = fake._resp

    def long_wait(
        status: int, body: Any = b"", headers: Any = None, ctype: str = "x"
    ) -> ZoteroResponse:
        out = real(status, body, headers, ctype)
        return ZoteroResponse(out.status, {**out.headers, "retry-after": "3600"}, out.body)

    fake._resp = long_wait  # type: ignore[method-assign]
    sleeper = Sleeper()
    with pytest.raises(ZoteroError, match="3600"):
        make(fake, sleep=sleeper).list_items()
    assert max(sleeper.waits, default=0) <= 20


# -- politeness and secrets ---------------------------------------------------------------------


def test_one_request_at_a_time_even_from_several_threads() -> None:
    fake = library_of(EXPECTED)
    busy = 0
    peak = 0
    lock = threading.Lock()
    real = fake.get

    def slow(url: str, headers: Any = None) -> ZoteroResponse:
        nonlocal busy, peak
        with lock:
            busy += 1
            peak = max(peak, busy)
        time.sleep(0.02)
        try:
            return real(url, headers)
        finally:
            with lock:
                busy -= 1

    fake.get = slow  # type: ignore[method-assign]
    src = make(fake)
    threads = [threading.Thread(target=src.list_items) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == 1


def test_requests_are_spaced_by_the_injected_sleep() -> None:
    sleeper = Sleeper()
    make(_many(4), page_size=1, sleep=sleeper).list_items()
    assert sleeper.waits and all(w > 0 for w in sleeper.waits)


def test_the_key_travels_in_a_header_and_never_in_the_url_or_with_a_name() -> None:
    fake = library_of(EXPECTED)
    make(fake, api_key="SECRETKEY123").list_items()
    for req in fake.requests:
        assert "SECRETKEY123" not in req.url
        assert req.headers["zotero-api-key"] == "SECRETKEY123"
        assert req.headers["zotero-api-version"] == "3"
        assert req.headers["user-agent"].startswith("knowledgeharness/")
        assert "@" not in req.headers["user-agent"]


def test_no_key_sends_no_key_header() -> None:
    fake = library_of(EXPECTED)
    make(fake).list_items()
    assert all("zotero-api-key" not in r.headers for r in fake.requests)


def test_a_key_does_not_appear_in_an_error_message() -> None:
    fake = library_of(EXPECTED)
    fake.private = True
    fake.fail[("GET", "/groups/30/items/top")] = (403, b"Forbidden SECRETKEY123")
    with pytest.raises(ZoteroError) as err:
        make(fake, api_key="SECRETKEY123").list_items()
    assert "SECRETKEY123" not in str(err.value) and "SECRETKEY123" not in repr(err.value)


# -- locate ---------------------------------------------------------------------------------------


def test_locate_gives_a_linked_files_path_and_no_text() -> None:
    fake = library_of(EXPECTED)
    fake.items["ITEM0003"]["meta"]["numChildren"] = 3
    fake.add(raw_item("CHLD0001", "attachment", parentItem="ITEM0003", linkMode="imported_file",
                      title="stored.pdf", contentType="application/pdf"))  # fmt: skip
    lee_path = "C:\\Sources\\Lee - 2015.pdf"
    fake.add(raw_item("CHLD0002", "attachment", parentItem="ITEM0003", linkMode="linked_file",
                      title="Lee.pdf", path=lee_path, contentType="application/pdf"))  # fmt: skip
    fake.add(raw_item("CHLD0003", "note", parentItem="ITEM0003", note="<p>n</p>"))
    loc = make(fake).locate("lee2015")
    assert loc == FileLocation(file=lee_path, text=None)


def test_locate_with_no_children_costs_no_extra_request_and_gives_none() -> None:
    fake = library_of(EXPECTED)
    src = make(fake)
    src.list_items()
    before = len(fake.requests)
    assert src.locate("lee2015") == FileLocation(None, None)
    assert len(fake.requests) == before


def test_locate_unknown_key_is_a_key_error() -> None:
    with pytest.raises(KeyError):
        make(library_of(EXPECTED)).locate("nobody1900")


def test_the_adapter_returns_immutable_references() -> None:
    ref: Reference = make(library_of(EXPECTED)).list_items()[0]
    with pytest.raises(AttributeError):
        ref.title = "changed"  # type: ignore[misc]
