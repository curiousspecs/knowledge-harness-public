"""Test rig for the citation check (increment 1): no test touches the network.

`no_network` blocks every socket for the test that uses it. `ScriptedTransport` answers
requests from a function or a table and records each one. `CutAfter` lets a number of
requests through and then fails the rest the way a dead network, a timeout or a server
error would.
"""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from knowledgeharness.citations.indexes import HttpResponse, Transport, TransportError
from knowledgeharness.clock import FixedClock

REPO_ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = REPO_ROOT / "fixtures"
RECORDINGS = FIXTURES_ROOT / "index-01" / "input" / "recordings"


@pytest.fixture
def no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    def refuse(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("a test opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    yield


@pytest.fixture
def fixed_clock() -> FixedClock:
    return FixedClock(datetime(2026, 11, 21, 12, 0, 0, tzinfo=UTC))


class Sleeper:
    """An injected sleep: records the wait and returns at once."""

    def __init__(self) -> None:
        self.waits: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.waits.append(seconds)


def json_response(
    body: Any, status: int = 200, headers: Mapping[str, str] | None = None
) -> HttpResponse:
    return HttpResponse(status, dict(headers or {}), json.dumps(body).encode("utf-8"))


class ScriptedTransport:
    """`handler(url)` returns an HttpResponse or raises TransportError. Requests are recorded.
    Fails the test if two requests to one host overlap (one request at a time per index)."""

    def __init__(self, handler: Callable[[str], HttpResponse]) -> None:
        self._handler = handler
        self.urls: list[str] = []
        self.headers: list[Mapping[str, str]] = []
        self._busy: dict[str, int] = {}
        self._lock = threading.Lock()
        self.max_overlap = 0

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        host = url.split("/")[2]
        with self._lock:
            self.urls.append(url)
            self.headers.append(dict(headers or {}))
            self._busy[host] = self._busy.get(host, 0) + 1
            self.max_overlap = max(self.max_overlap, self._busy[host])
        try:
            return self._handler(url)
        finally:
            with self._lock:
                self._busy[host] -= 1


class CutAfter:
    """Lets `n` requests through to `inner`, then fails the rest.

    mode "dead": the network is unreachable; "timeout": every request times out;
    "http500": every request answers HTTP 500; "empty": HTTP 200 with an empty body.
    `heal()` lets everything through again (the network returns)."""

    def __init__(self, inner: Transport, n: int, mode: str = "dead") -> None:
        self.inner = inner
        self.n = n
        self.mode = mode
        self.seen = 0
        self.refused: list[str] = []
        self._healed = False

    def heal(self) -> None:
        self._healed = True

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> HttpResponse:
        self.seen += 1
        if self._healed or self.seen <= self.n:
            return self.inner.get(url, headers)
        self.refused.append(url)
        if self.mode == "dead":
            raise TransportError("network unreachable")
        if self.mode == "timeout":
            raise TransportError("timed out")
        if self.mode == "http500":
            return HttpResponse(500, {}, b"Internal Server Error")
        if self.mode == "empty":
            return HttpResponse(200, {}, b"")
        raise ValueError(self.mode)
