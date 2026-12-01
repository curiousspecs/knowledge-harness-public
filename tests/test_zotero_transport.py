"""Zotero transports: recording (with redaction), replay, and the live transport's limits.

No socket is opened: the live transport is exercised through a patched `urlopen`.
"""

from __future__ import annotations

import io
import json
import urllib.error
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from cc_rig import no_network  # noqa: F401
from zotero_world import FakeZotero, raw_item

from knowledgeharness.clock import FixedClock
from knowledgeharness.refsource.zotero_http import (
    LiveZoteroTransport,
    RecordingZoteroTransport,
    ReplayZoteroTransport,
    ZoteroResponse,
    ZoteroTransportError,
)

pytestmark = pytest.mark.usefixtures("no_network")

URL = "https://api.zotero.org/groups/30/items/top?format=json&limit=100&start=0"


class Counting:
    def __init__(self, resp: ZoteroResponse) -> None:
        self.resp, self.calls = resp, 0

    def get(self, url: str, headers: Any = None) -> ZoteroResponse:
        self.calls += 1
        return self.resp


def clock() -> FixedClock:
    return FixedClock(datetime(2026, 11, 21, 12, 0, 0, tzinfo=UTC))


def body_with_personal_data() -> bytes:
    item = raw_item("AAAA1111", "book", title="T", abstractNote="Publisher text.")
    item["meta"].update(
        createdByUser={"id": 1, "username": "someone", "name": "Some One"},
        lastModifiedByUser={"id": 2, "username": "other", "name": ""},
    )
    return json.dumps([item]).encode("utf-8")


def test_an_answer_is_recorded_once_then_replayed_without_the_inner_transport(
    tmp_path: Path,
) -> None:
    headers = {"content-type": "application/json", "total-results": "1", "zotero-api-key": "NOPE"}
    inner = Counting(ZoteroResponse(200, headers, body_with_personal_data()))
    rec = RecordingZoteroTransport(inner, tmp_path, clock=clock())
    first = rec.get(URL, {"Zotero-API-Key": "SECRET"})
    second = rec.get(URL, {"Zotero-API-Key": "SECRET"})
    assert inner.calls == 1 and first.body == second.body
    assert ReplayZoteroTransport(tmp_path).get(URL).body == first.body
    files = list((tmp_path / "api.zotero.org").glob("*.json"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "SECRET" not in text and "NOPE" not in text and "zotero-api-key" not in text.lower()
    saved = json.loads(text)
    assert saved["url"] == URL and saved["status"] == 200
    assert saved["headers"] == {"content-type": "application/json", "total-results": "1"}
    assert saved["recorded_at"] == "2026-11-21T12:00:00+00:00"


def test_people_and_publisher_abstracts_are_removed_before_a_recording_is_stored(
    tmp_path: Path,
) -> None:
    inner = Counting(ZoteroResponse(200, {}, body_with_personal_data()))
    resp = RecordingZoteroTransport(inner, tmp_path, clock=clock()).get(URL)
    assert b"someone" not in resp.body and b"Publisher text" not in resp.body
    saved = json.loads(next((tmp_path / "api.zotero.org").glob("*.json")).read_text("utf-8"))
    assert saved["redacted"] == ["abstractNote", "createdByUser", "lastModifiedByUser"]
    item = json.loads(saved["body"])[0]
    assert item["data"]["title"] == "T" and "createdByUser" not in item["meta"]


@pytest.mark.parametrize(
    "resp",
    [ZoteroResponse(429, {}, b"slow"), ZoteroResponse(500, {}, b"[]"), ZoteroResponse(200, {}, b""),
     ZoteroResponse(403, {}, b"Forbidden")],
)  # fmt: skip
def test_only_authoritative_answers_are_recorded(resp: ZoteroResponse, tmp_path: Path) -> None:
    inner = Counting(resp)
    rec = RecordingZoteroTransport(inner, tmp_path, clock=clock())
    rec.get(URL)
    rec.get(URL)
    assert inner.calls == 2 and not list(tmp_path.rglob("*.json"))


def test_a_404_with_a_body_is_recorded(tmp_path: Path) -> None:
    inner = Counting(ZoteroResponse(404, {"content-type": "text/html"}, b"Item does not exist"))
    RecordingZoteroTransport(inner, tmp_path, clock=clock()).get(URL)
    replayed = ReplayZoteroTransport(tmp_path).get(URL)
    assert (replayed.status, replayed.body) == (404, b"Item does not exist")


def test_replay_without_a_recording_is_an_error_and_replay_and_recording_never_write(
    tmp_path: Path,
) -> None:
    with pytest.raises(ZoteroTransportError, match="no recording"):
        ReplayZoteroTransport(tmp_path).get(URL)
    with pytest.raises(ZoteroTransportError, match="replay"):
        ReplayZoteroTransport(tmp_path).send("POST", URL, {}, b"[]")
    with pytest.raises(ZoteroTransportError, match="recording"):
        RecordingZoteroTransport(FakeZotero(), tmp_path, clock=clock()).send("POST", URL, {}, b"[]")


class _Reply(io.BytesIO):
    def __init__(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        super().__init__(body)
        self.status, self.headers = status, headers

    def __enter__(self) -> _Reply:
        return self

    def __exit__(self, *a: Any) -> None:
        return None


def test_the_live_transport_sends_a_generic_agent_and_the_given_headers_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[Any] = []

    def fake_open(req: Any, timeout: float = 0) -> _Reply:
        seen.append(req)
        return _Reply(200, b"[]", {"Total-Results": "0", "Content-Type": "application/json"})

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    resp = LiveZoteroTransport().get(URL, {"Zotero-API-Version": "3"})
    assert resp.status == 200 and resp.headers["total-results"] == "0"
    assert seen[0].get_method() == "GET"
    assert seen[0].full_url == URL
    sent = {k.lower(): v for k, v in seen[0].header_items()}
    assert set(sent) <= {"zotero-api-version", "user-agent"}


def test_the_live_transport_returns_http_errors_as_answers_and_network_errors_as_errors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def http_error(req: Any, timeout: float = 0) -> Any:
        raise urllib.error.HTTPError(
            req.full_url, 429, "x", {"Retry-After": "3"}, io.BytesIO(b"slow")
        )  # type: ignore[arg-type]

    monkeypatch.setattr("urllib.request.urlopen", http_error)
    resp = LiveZoteroTransport().get(URL, {})
    assert (resp.status, resp.headers["retry-after"], resp.body) == (429, "3", b"slow")

    def timeout(req: Any, timeout: float = 0) -> Any:
        raise TimeoutError

    monkeypatch.setattr("urllib.request.urlopen", timeout)
    with pytest.raises(ZoteroTransportError, match="timed out"):
        LiveZoteroTransport().get(URL, {})

    def refused(req: Any, timeout: float = 0) -> Any:
        raise urllib.error.URLError(ConnectionRefusedError("no"))

    monkeypatch.setattr("urllib.request.urlopen", refused)
    with pytest.raises(ZoteroTransportError, match="unreachable"):
        LiveZoteroTransport().get(URL, {})


def test_the_live_transport_posts_and_patches_json_but_nothing_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    methods: list[str] = []

    def fake_open(req: Any, timeout: float = 0) -> _Reply:
        methods.append(req.get_method())
        assert req.data == b'{"a": 1}'
        return _Reply(204, b"", {})

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    live = LiveZoteroTransport()
    live.send("POST", "https://api.zotero.org/groups/30/items", {}, b'{"a": 1}')
    live.send("PATCH", "https://api.zotero.org/groups/30/items/AAAA1111", {}, b'{"a": 1}')
    assert methods == ["POST", "PATCH"]
    for bad in ("DELETE", "PUT", "OPTIONS"):
        with pytest.raises(ZoteroTransportError):
            live.send(bad, "https://api.zotero.org/groups/30/items/AAAA1111", {}, None)
    assert methods == ["POST", "PATCH"]
