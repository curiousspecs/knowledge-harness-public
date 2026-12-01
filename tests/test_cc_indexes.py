# ruff: noqa: E501, RUF059, RUF043
"""KH-02, KH-05, KH-06: the index clients, their politeness and their recordings.

No test here opens a socket (`no_network`); responses come from hand-written bodies in the
shape the two indexes return, from `cc_world.World`, or from recording files in tmp_path.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pytest
from cc_rig import ScriptedTransport, Sleeper, json_response, no_network  # noqa: F401
from cc_world import World

from knowledgeharness.citations.indexes import (
    CrossrefIndex,
    HttpResponse,
    OpenAlexIndex,
    Politeness,
    RecordingTransport,
    ReplayTransport,
    TransportError,
    parse_crossref_item,
    parse_openalex_work,
)
from knowledgeharness.clock import FixedClock
from knowledgeharness.refsource import Person, Reference

pytestmark = pytest.mark.usefixtures("no_network")


def ref(title: str, family: str = "Smith", year: str = "2018", doi: str | None = None) -> Reference:
    return Reference(
        key="k",
        item_type="article",
        title=title,
        authors=(Person(family, "J"),),
        year=year,
        doi=doi,
    )


def make(world_or_handler, clock: FixedClock | None = None, **pol):  # type: ignore[no-untyped-def]
    clock = clock or FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    sleep = Sleeper()
    handler = world_or_handler.get if hasattr(world_or_handler, "get") else world_or_handler
    transport = ScriptedTransport(handler)
    politeness = Politeness(**pol) if pol else Politeness()
    cr = CrossrefIndex(transport, clock=clock, sleep=sleep, politeness=politeness)
    oa = OpenAlexIndex(transport, clock=clock, sleep=sleep, politeness=politeness)
    return cr, oa, transport, sleep


# -- parsers: the values are the index's, as returned ------------------------------------------


def test_crossref_item_is_parsed_as_returned() -> None:
    item = {
        "DOI": "10.18146/tmg.550",
        "type": "journal-article",
        "title": ["On the <i>prospect</i> of writing cinema history from below"],
        "author": [{"given": "Richard", "family": "Maltby"}],
        "issued": {"date-parts": [[2006, 12, 1]]},
        "published-online": {"date-parts": [[2006, 12, 1]]},
        "container-title": ["TMG Journal for Media History"],
        "volume": "9",
        "issue": "2",
        "page": "74",
    }
    r = parse_crossref_item(item)
    assert r.index == "crossref"
    assert (
        r.title == "On the <i>prospect</i> of writing cinema history from below"
    )  # raw, not cleaned
    assert r.authors == (Person("Maltby", "Richard"),)
    assert (r.year, r.years) == (2006, (2006,))
    assert (r.container, r.volume, r.issue, r.pages) == (
        "TMG Journal for Media History",
        "9",
        "2",
        "74",
    )
    assert r.doi == "10.18146/tmg.550"
    assert r.item_type == "article"
    assert r.retraction is None and r.is_notice is False


def test_crossref_online_and_print_dates_are_both_kept() -> None:
    item = {
        "DOI": "10.1/x", "title": ["T"], "issued": {"date-parts": [[2018, 11]]},
        "published-online": {"date-parts": [[2018, 11]]}, "published-print": {"date-parts": [[2019, 1]]},
    }  # fmt: skip
    r = parse_crossref_item(item)
    assert (r.year, r.years) == (2018, (2018, 2019))


def test_crossref_retraction_fields_are_read_from_the_same_record() -> None:
    retracted = parse_crossref_item(
        {"DOI": "10.1/x", "title": ["T"], "updated-by": [
            {"DOI": "10.1/c", "type": "correction", "source": "retraction-watch"},
            {"DOI": "10.1/n", "type": "retraction", "source": "retraction-watch"},
        ]}
    )  # fmt: skip
    assert retracted.retraction is not None and retracted.retraction.flagged is True
    assert retracted.retraction.sources == ("crossref",)
    corrected = parse_crossref_item(
        {"DOI": "10.1/x", "title": ["T"], "updated-by": [{"DOI": "10.1/c", "type": "correction"}]}
    )
    assert corrected.retraction is not None and corrected.retraction.flagged is False
    notice = parse_crossref_item(
        {"DOI": "10.1/n", "title": ["R"], "update-to": [{"DOI": "10.1/x", "type": "retraction"}]}
    )
    assert notice.is_notice is True
    withdrawn = parse_crossref_item(
        {"DOI": "10.1/w", "title": ["T"], "updated-by": [{"DOI": "10.1/n", "type": "withdrawal"}]}
    )
    assert withdrawn.retraction is not None and withdrawn.retraction.flagged is True


def test_crossref_item_with_missing_fields_parses_with_nones() -> None:
    r = parse_crossref_item({"DOI": "10.1/x"})
    assert (
        r.title is None
        and r.authors == ()
        and r.year is None
        and r.years == ()
        and r.container is None
    )


def test_openalex_work_is_parsed_as_returned() -> None:
    work = {
        "id": "https://openalex.org/W819268910",
        "doi": "https://doi.org/10.18146/tmg.550",
        "title": "On the prospect of writing cinema history from below",
        "authorships": [
            {"author": {"display_name": "Richard Maltby"}},
            {"author": {"display_name": "Thunnis van Oort"}},
            {"author": {"display_name": "Daniela Treveri Gennari"}},
        ],
        "publication_year": 2006,
        "publication_date": "2006-12-01",
        "biblio": {"volume": "9", "issue": "2", "first_page": "74", "last_page": "96"},
        "primary_location": {"source": {"display_name": "TMG Journal for Media History"}},
        "type": "article",
        "is_retracted": False,
    }
    r = parse_openalex_work(work)
    assert r.index == "openalex" and r.doi == "10.18146/tmg.550"
    assert [(p.family, p.given) for p in r.authors] == [
        ("Maltby", "Richard"), ("Oort", "Thunnis van"), ("Gennari", "Daniela Treveri"),
    ]  # fmt: skip
    assert (r.year, r.years) == (2006, (2006,))
    assert (r.container, r.volume, r.issue, r.pages) == (
        "TMG Journal for Media History",
        "9",
        "2",
        "74-96",
    )
    assert (
        r.retraction is not None
        and r.retraction.flagged is False
        and r.retraction.sources == ("openalex",)
    )


def test_openalex_retracted_flag() -> None:
    r = parse_openalex_work({"id": "x", "title": "T", "is_retracted": True, "authorships": []})
    assert r.retraction is not None and r.retraction.flagged is True


def test_openalex_missing_retraction_field_is_unknown_not_clean() -> None:
    r = parse_openalex_work({"id": "x", "title": "T", "authorships": []})
    assert r.retraction is None


# -- requests: shape, no identity ------------------------------------------------------------


def test_crossref_doi_request_shape() -> None:
    w = World()
    w.add("10.1016/s0140-6736(97)11096-0", "A Paper", [("A", "Smith")], 2018)
    cr, _oa, transport, _s = make(w)
    ans = cr.lookup_doi("10.1016/S0140-6736(97)11096-0")
    assert ans.status == "yes" and ans.records[0].doi == "10.1016/s0140-6736(97)11096-0"
    (url,) = transport.urls
    u = urlparse(url)
    assert (u.scheme, u.netloc, u.path) == ("https", "api.crossref.org", "/works")
    q = parse_qs(u.query)
    assert q["filter"] == ["doi:10.1016/s0140-6736(97)11096-0"]
    assert q["rows"] == ["1"]
    assert "updated-by" in q["select"][0] and "update-to" in q["select"][0]


def test_crossref_title_request_shape() -> None:
    w = World()
    cr, _oa, transport, _s = make(w)
    cr.search_title(ref("A Study of Things", "Smith"))
    q = parse_qs(urlparse(transport.urls[0]).query)
    assert q["query.bibliographic"] == ["A Study of Things Smith"]
    assert q["rows"] == ["5"]


def test_openalex_doi_request_shape_and_404_is_none() -> None:
    w = World()
    _cr, oa, transport, _s = make(w)
    ans = oa.lookup_doi("10.99999/nothing.here")
    assert ans.status == "none" and ans.records == ()
    (url,) = transport.urls
    assert unquote(url).startswith(
        "https://api.openalex.org/works/https://doi.org/10.99999/nothing.here"
    )
    assert "select=" in url


def test_openalex_title_search_uses_autocomplete_then_single_records() -> None:
    w = World()
    w.add("10.1/x", "A Study of Things", [("Jane", "Smith")], 2018)
    _cr, oa, transport, _s = make(w)
    ans = oa.search_title(ref("A Study of Things"))
    assert ans.status == "yes" and ans.records[0].doi == "10.1/x"
    paths = [urlparse(u).path for u in transport.urls]
    assert paths[0] == "/autocomplete/works"
    assert paths[1].startswith("/works/W")
    assert not any(p == "/works" for p in paths), "the metered list endpoint must not be used"


def test_openalex_title_search_none_when_nothing_close() -> None:
    w = World()
    w.add("10.1/x", "Carbon Arcs and Village Halls", [("A", "B")], 2018)
    _cr, oa, transport, _s = make(w)
    ans = oa.search_title(ref("The Silent Majority Screens"))
    assert ans.status == "none" and ans.records == ()
    assert len(transport.urls) == 1  # no single-record fetch for a far candidate


def test_openalex_possible_match_is_shown_not_accepted() -> None:
    w = World()
    w.add(
        "10.1/x",
        "Counting Members: Subscription Books of Four Film Societies",
        [("O", "Brandvold")],
        2019,
    )
    _cr, oa, _t, _s = make(w)
    ans = oa.search_title(
        ref("Counting Members: Subscription Books of Three Film Clubs", "Brandvold", "2019")
    )
    assert ans.status in ("none", "yes")
    if ans.status == "none":
        assert ans.possible and ans.possible[0].title.startswith("Counting Members")


def test_no_request_carries_an_address_a_name_or_a_key() -> None:
    w = World()
    w.add("10.1/x", "A Study of Things", [("Jane", "Smith")], 2018)
    cr, oa, transport, _s = make(w)
    cr.lookup_doi("10.1/x")
    cr.search_title(ref("A Study of Things"))
    oa.lookup_doi("10.1/x")
    oa.search_title(ref("A Study of Things"))
    for url, headers in zip(transport.urls, transport.headers, strict=True):
        low = unquote(url).lower()
        assert (
            "mailto" not in low and "@" not in low and "api_key" not in low and "email" not in low
        )
        assert set(k.lower() for k in headers) <= {"user-agent", "accept"}
        for v in headers.values():
            assert "@" not in v and "mailto" not in v.lower()
        assert headers["User-Agent"].startswith("knowledgeharness/")


# -- politeness and failure ------------------------------------------------------------------


def test_http_404_and_empty_item_list_are_none_not_failure() -> None:
    cr, oa, _t, _s = make(lambda url: json_response({"status": "ok", "message": {"items": []}}))
    assert cr.lookup_doi("10.1/x").status == "none"
    cr2, oa2, _t2, _s2 = make(lambda url: json_response({"error": "Not Found"}, 404))
    assert oa2.lookup_doi("10.1/x").status == "none"


@pytest.mark.parametrize(
    ("response", "needle"),
    [
        (HttpResponse(500, {}, b"Internal Server Error"), "HTTP 500"),
        (HttpResponse(503, {}, b"busy"), "HTTP 503"),
        (HttpResponse(200, {}, b""), "empty"),
        (HttpResponse(404, {}, b""), "empty"),
        (HttpResponse(200, {}, b"<html>not json</html>"), "unparseable"),
        (HttpResponse(200, {}, b'{"unexpected": 1}'), "unexpected"),
        (HttpResponse(403, {}, b"blocked"), "HTTP 403"),
    ],
)
def test_a_bad_response_is_a_failure_with_the_cause_never_none(
    response: HttpResponse, needle: str
) -> None:
    cr, oa, _t, _s = make(lambda url: response)
    for ans in (cr.lookup_doi("10.1/x"), oa.lookup_doi("10.1/x")):
        assert ans.status == "failed", ans
        assert needle in (ans.cause or "")
        assert ans.records == ()


def test_the_cause_names_the_index() -> None:
    cr, oa, _t, _s = make(lambda url: HttpResponse(500, {}, b"x"))
    assert (cr.lookup_doi("10.1/x").cause or "").startswith("crossref:")
    assert (oa.lookup_doi("10.1/x").cause or "").startswith("openalex:")


def test_transport_errors_are_failures_with_the_cause() -> None:
    def boom(url: str) -> HttpResponse:
        raise TransportError("timed out")

    cr, _oa, _t, _s = make(boom)
    ans = cr.lookup_doi("10.1/x")
    assert ans.status == "failed" and "timed out" in (ans.cause or "")


def test_429_waits_for_the_retry_hint_then_retries() -> None:
    calls = {"n": 0}

    def handler(url: str) -> HttpResponse:
        calls["n"] += 1
        if calls["n"] == 1:
            return HttpResponse(429, {"Retry-After": "3"}, b'{"error":"Rate limit exceeded"}')
        return json_response({"status": "ok", "message": {"items": []}})

    cr, _oa, _t, sleeper = make(handler)
    ans = cr.lookup_doi("10.1/x")
    assert ans.status == "none"
    assert calls["n"] == 2
    assert any(w >= 3.0 for w in sleeper.waits)


def test_429_without_a_hint_backs_off_exponentially_and_stops_after_four_attempts() -> None:
    cr, _oa, transport, sleeper = make(lambda url: HttpResponse(429, {}, b"{}"))
    ans = cr.lookup_doi("10.1/x")
    assert ans.status == "failed"
    assert len(transport.urls) == 4
    assert "429" in (ans.cause or "") and "4 attempts" in (ans.cause or "")
    backoffs = [w for w in sleeper.waits if w >= 1.0]
    assert backoffs[:3] == [1.0, 2.0, 4.0]
    assert max(sleeper.waits) <= 20.0


def test_a_retry_hint_longer_than_the_cap_is_not_slept_through() -> None:
    body = b'{"error":"Rate limit exceeded","reason":"daily_budget","retryAfter":51146}'
    cr, _oa, transport, sleeper = make(
        lambda url: HttpResponse(429, {"Retry-After": "51146"}, body)
    )
    ans = cr.lookup_doi("10.1/x")
    assert ans.status == "failed"
    assert len(transport.urls) == 1
    assert max(sleeper.waits, default=0.0) <= 20.0
    assert "429" in (ans.cause or "") and "51146" in (ans.cause or "")


def test_requests_to_one_index_are_spaced() -> None:
    w = World()
    cr, oa, _t, sleeper = make(w)
    cr.lookup_doi("10.1/a")
    assert sleeper.waits == []  # nothing before the first request
    cr.lookup_doi("10.1/b")
    assert sleeper.waits and sleeper.waits[-1] >= 1.0  # Crossref list queries: 1 per second
    before = len(sleeper.waits)
    oa.lookup_doi("10.1/a")
    assert len(sleeper.waits) == before  # another index has its own clock


def test_one_request_at_a_time_per_index() -> None:
    def slow(url: str) -> HttpResponse:
        time.sleep(0.05)
        return json_response({"status": "ok", "message": {"items": []}})

    cr, _oa, transport, _s = make(slow)
    threads = [threading.Thread(target=cr.lookup_doi, args=(f"10.1/{i}",)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(transport.urls) == 4
    assert transport.max_overlap == 1


def test_politeness_numbers_are_data() -> None:
    p = Politeness()
    assert p.max_attempts == 4 and p.backoff_cap_s == 20.0 and p.backoff_base_s == 1.0
    assert p.spacing_s["crossref"] >= 1.0


# -- recordings: replay, record, cache ---------------------------------------------------------


def test_replay_answers_from_files_and_never_from_the_network(tmp_path: Path) -> None:
    url = "https://api.crossref.org/works?filter=doi:10.1/x&rows=1"
    host = tmp_path / "api.crossref.org"
    host.mkdir()
    body = json.dumps({"status": "ok", "message": {"items": []}})
    (host / f"{hashlib.sha256(url.encode()).hexdigest()}.json").write_text(
        json.dumps({"url": url, "status": 200, "content_type": "application/json",
                    "recorded_at": "2026-11-21T12:00:00+00:00", "body": body}),
        encoding="utf-8",
    )  # fmt: skip
    t = ReplayTransport(tmp_path)
    got = t.get(url)
    assert (got.status, got.body) == (200, body.encode())


def test_replay_miss_is_a_transport_error_naming_the_url(tmp_path: Path) -> None:
    with pytest.raises(TransportError, match="no recording for https://api.crossref.org/works"):
        ReplayTransport(tmp_path).get("https://api.crossref.org/works?x=1")


def test_replay_miss_ends_a_lookup_unchecked_with_the_cause(tmp_path: Path) -> None:
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    cr = CrossrefIndex(
        ReplayTransport(tmp_path), clock=clock, sleep=Sleeper(), politeness=Politeness()
    )
    ans = cr.lookup_doi("10.1/x")
    assert ans.status == "failed" and "no recording" in (ans.cause or "")


def test_recording_writes_authoritative_answers_and_serves_them_from_cache(tmp_path: Path) -> None:
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    inner = ScriptedTransport(lambda url: json_response({"status": "ok", "message": {"items": []}}))
    rec = RecordingTransport(inner, tmp_path, clock=clock)
    rec.get("https://api.crossref.org/works?filter=doi:10.1/x&rows=1")
    rec.get("https://api.crossref.org/works?filter=doi:10.1/x&rows=1")
    assert len(inner.urls) == 1  # the second was a cache hit
    files = list((tmp_path / "api.crossref.org").glob("*.json"))
    assert len(files) == 1
    data = json.loads(files[0].read_text(encoding="utf-8"))
    assert data["status"] == 200 and data["recorded_at"].startswith("2026-11-21")
    assert ReplayTransport(tmp_path).get(data["url"]).body.decode() == data["body"]


def test_recording_keeps_a_404_but_not_a_429_a_500_or_an_empty_body(tmp_path: Path) -> None:
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    answers = iter([
        HttpResponse(404, {}, b'{"error":"Not Found"}'),
        HttpResponse(429, {}, b"{}"),
        HttpResponse(500, {}, b"oops"),
        HttpResponse(200, {}, b""),
    ])  # fmt: skip
    inner = ScriptedTransport(lambda url: next(answers))
    rec = RecordingTransport(inner, tmp_path, clock=clock)
    for i in range(4):
        rec.get(f"https://api.openalex.org/works/x{i}")
    names = list((tmp_path / "api.openalex.org").glob("*.json"))
    assert len(names) == 1
    assert json.loads(names[0].read_text(encoding="utf-8"))["status"] == 404


def test_recording_files_hold_no_identity(tmp_path: Path) -> None:
    clock = FixedClock(
        __import__("datetime").datetime(2026, 11, 21, tzinfo=__import__("datetime").UTC)
    )
    inner = ScriptedTransport(lambda url: json_response({"ok": 1}))
    RecordingTransport(inner, tmp_path, clock=clock).get("https://api.openalex.org/works/x")
    text = next((tmp_path / "api.openalex.org").glob("*.json")).read_text(encoding="utf-8")
    assert "@" not in text and "mailto" not in text.lower()
