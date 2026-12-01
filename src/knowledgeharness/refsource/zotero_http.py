"""HTTP for the Zotero adapter: one live transport, one recording transport, one replay.

Only `api.zotero.org` is ever contacted. The live transport offers GET, POST and PATCH and
nothing else: there is no way through it to send a DELETE. A recording keeps the response
headers the adapter reads and nothing from the request, so no key is ever stored.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import urlparse

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.refsource import zotero_guards as guards

API_HOST = "api.zotero.org"
BASE_URL = f"https://{API_HOST}"
USER_AGENT = f"knowledgeharness/{__version__}"
# The response headers a recording keeps. Nothing else is stored.
KEPT_HEADERS = ("content-type", "total-results", "last-modified-version", "link", "backoff")


@dataclass(frozen=True)
class ZoteroResponse:
    status: int
    headers: Mapping[str, str]  # keys lower-case
    body: bytes


class ZoteroTransportError(Exception):
    """No HTTP answer at all: unreachable, timed out, refused or not recorded."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


class MethodRefused(ZoteroTransportError):
    """A method the adapter never uses (a delete among them) was asked for."""


class ZoteroTransport(Protocol):
    def get(self, url: str, headers: Mapping[str, str] | None = None) -> ZoteroResponse: ...

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> ZoteroResponse: ...


def _lower(headers: Mapping[str, str]) -> dict[str, str]:
    return {str(k).lower(): str(v) for k, v in headers.items()}


class LiveZoteroTransport:
    """HTTPS with urllib to api.zotero.org. Sends a generic product User-Agent and the
    headers it is given; nothing that names anyone."""

    def __init__(self, timeout: float = 20.0) -> None:
        self._timeout = timeout

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> ZoteroResponse:
        return self._open("GET", url, headers, None)

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> ZoteroResponse:
        return self._open(method, url, headers, body)

    def _open(
        self, method: str, url: str, headers: Mapping[str, str] | None, body: bytes | None
    ) -> ZoteroResponse:
        problem = guards.method_problem(method)
        if problem:
            raise MethodRefused(problem)
        parts = urlparse(url)
        if parts.scheme != "https" or parts.hostname != API_HOST:
            raise ZoteroTransportError(f"host not allowed: {parts.hostname}")
        sent = {"User-Agent": USER_AGENT, **dict(headers or {})}
        req = urllib.request.Request(url, data=body, headers=sent, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as r:
                return ZoteroResponse(r.status, _lower(dict(r.headers.items())), r.read())
        except urllib.error.HTTPError as exc:
            return ZoteroResponse(exc.code, _lower(dict(exc.headers.items())), exc.read())
        except TimeoutError:
            raise ZoteroTransportError("timed out") from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError | socket.timeout):
                raise ZoteroTransportError("timed out") from None
            raise ZoteroTransportError(f"network unreachable ({exc.reason})") from None
        except OSError as exc:
            raise ZoteroTransportError(f"network unreachable ({exc})") from None


def _recording_path(root: Path, url: str) -> Path:
    return Path(root) / API_HOST / f"{hashlib.sha256(url.encode('utf-8')).hexdigest()}.json"


def _read_recording(root: Path, url: str) -> ZoteroResponse | None:
    path = _recording_path(root, url)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return ZoteroResponse(int(data["status"]), dict(data["headers"]), data["body"].encode("utf-8"))


class ReplayZoteroTransport:
    """Answers GETs from recording files. Opens no socket and sends no write."""

    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> ZoteroResponse:
        found = _read_recording(self._root, url)
        if found is None:
            raise ZoteroTransportError(f"no recording for {url}")
        return found

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> ZoteroResponse:
        raise ZoteroTransportError("replay never writes")


class RecordingZoteroTransport:
    """Cache, then the inner transport. Each authoritative answer (HTTP 200 JSON, or 404 with
    a body) is stored once, with people and publisher abstracts removed; 429, 5xx, 403 and
    empty bodies are never stored. Reads only: it has no write."""

    def __init__(self, inner: ZoteroTransport, root: Path | str, *, clock: Clock) -> None:
        self._inner = inner
        self._root = Path(root)
        self._clock = clock

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> ZoteroResponse:
        cached = _read_recording(self._root, url)
        if cached is not None:
            return cached
        resp = self._inner.get(url, headers)
        if resp.status not in (200, 404) or not resp.body:
            return resp
        body = resp.body
        redacted: list[str] = []
        if resp.status == 200:
            try:
                parsed = json.loads(resp.body)
            except ValueError:
                return resp  # not JSON: nothing to redact, so nothing is stored
            clean, redacted = guards.redact(parsed)
            body = json.dumps(clean, ensure_ascii=False, indent=1).encode("utf-8")
        kept = {k: v for k, v in _lower(resp.headers).items() if k in KEPT_HEADERS}
        path = _recording_path(self._root, url)
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "url": url,
            "status": resp.status,
            "headers": kept,
            "recorded_at": self._clock.now().isoformat(),
            "redacted": sorted(set(redacted)),
            "body": body.decode("utf-8"),
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )
        os.replace(tmp, path)
        return ZoteroResponse(resp.status, resp.headers, body)

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> ZoteroResponse:
        raise ZoteroTransportError("a recording transport never writes")
