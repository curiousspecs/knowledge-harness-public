"""Stand-ins for Google's calendar API (increment T). They open no socket.

`RecordedGCal` replays the synthetic recordings in `fixtures/gcal-01` (written from the v3
resource shapes, not recorded from Google). `ScriptedGCal` answers from a list the test gives.
Both record every request, so a test can say what was sent and, above all, what was not.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlparse

from knowledgeharness.calendars.google import GCalResponse

RECORDINGS = Path(__file__).resolve().parents[1] / "fixtures" / "gcal-01" / "input" / "recordings"
BASE = "https://www.googleapis.com"


class Unrecorded(AssertionError):
    """A request nothing was recorded for: the adapter sent something it was not meant to."""


@dataclass(frozen=True)
class Req:
    method: str
    url: str
    headers: Mapping[str, str]
    body: bytes | None

    @property
    def path(self) -> str:
        return urlparse(self.url).path

    @property
    def query(self) -> dict[str, str]:
        return dict(parse_qsl(urlparse(self.url).query, keep_blank_values=True))

    @property
    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8")) if self.body else None


def _response(spec: Mapping[str, Any]) -> GCalResponse:
    body = spec["body"]
    raw = body.encode("utf-8") if isinstance(body, str) else json.dumps(body).encode("utf-8")
    if body == "":
        raw = b""
    return GCalResponse(int(spec["status"]), dict(spec.get("headers") or {}), raw)


@dataclass
class RecordedGCal:
    """Replay one scenario folder, one recording per request, in file-name order."""

    scenario: str
    requests: list[Req] = field(default_factory=list)
    _queue: list[dict[str, Any]] = field(default_factory=list)
    _unserved: set[int] = field(default_factory=set)

    def __post_init__(self) -> None:
        folder = RECORDINGS / self.scenario
        self._queue = [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))
        ]
        self._unserved = {id(rec) for rec in self._queue}

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> GCalResponse:
        req = Req(method, url, {k.lower(): v for k, v in (headers or {}).items()}, body)
        self.requests.append(req)
        key = (method, req.path, req.query)
        matches = [
            i
            for i, rec in enumerate(self._queue)
            if (rec["request"]["method"], rec["request"]["path"], rec["request"]["query"]) == key
        ]
        if not matches:
            raise Unrecorded(f"{method} {req.path} {req.query}")
        rec = self._queue[matches[0]]
        self._unserved.discard(id(rec))
        # A write is served once. A read is served in order, and the last one for its key is
        # served again (the reader asks twice: the read and the probe).
        if method != "GET" or len(matches) > 1:
            del self._queue[matches[0]]
        return _response(rec["response"])

    def writes(self) -> list[Req]:
        return [r for r in self.requests if r.method != "GET"]

    def left(self) -> int:
        """Recordings never served: a request the fixture expected and the adapter did not make."""
        return len(self._unserved)


@dataclass
class ScriptedGCal:
    """Answers each request with the next response given, whatever it was."""

    responses: list[GCalResponse]
    requests: list[Req] = field(default_factory=list)

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> GCalResponse:
        self.requests.append(
            Req(method, url, {k.lower(): v for k, v in (headers or {}).items()}, body)
        )
        if not self.responses:
            raise Unrecorded(f"{method} {url}")
        return self.responses.pop(0)

    def writes(self) -> list[Req]:
        return [r for r in self.requests if r.method != "GET"]


def json_response(status: int, body: Any, headers: Mapping[str, str] | None = None) -> GCalResponse:
    return GCalResponse(
        status, {"content-type": "application/json", **(headers or {})}, json.dumps(body).encode()
    )
