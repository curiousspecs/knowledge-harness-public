"""The `zotero` adapter of the Reference Source port (KH-55): the Zotero Web API, read-only.

`ZoteroSource` lists items, gets one by Zotero key, citation key or DOI, and gives an item's
linked file. It has no write. Writes are in `zotero_write` and exist only behind the Write
Gate. The API key, if any, travels in a header and appears in no URL, record or message.

Failures are never empty answers: a private library, a rate limit that does not clear, a
server error, an empty body, a listing that returns fewer items than the library reports,
and a request with no recording all raise `ZoteroError` with the cause.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from knowledgeharness.refsource import zotero_guards as guards
from knowledgeharness.refsource.port import FileLocation, Person, Reference
from knowledgeharness.refsource.zotero_http import (
    BASE_URL,
    USER_AGENT,
    MethodRefused,
    ZoteroResponse,
    ZoteroTransport,
    ZoteroTransportError,
)
from knowledgeharness.textnorm import normalise_doi

_LIBRARY = re.compile(r"^(users|groups)/\d+$")
_RETRYABLE_CAUSES = ("timed out", "network unreachable")
_ITEM_TYPES = {
    "journalArticle": "article", "book": "book", "bookSection": "chapter", "report": "report",
}  # fmt: skip
_CONTAINER_FIELDS = (
    "publicationTitle", "bookTitle", "proceedingsTitle", "websiteTitle", "blogTitle",
    "encyclopediaTitle", "dictionaryTitle",
)  # fmt: skip
_PUBLISHER_FIELDS = ("publisher", "institution", "university")
_ET_AL = frozenset({"et al.", "et al", "others"})


class ZoteroError(Exception):
    """A Zotero request failed. `cause` says why; it never holds the API key."""

    def __init__(self, cause: str) -> None:
        super().__init__(cause)
        self.cause = cause


@dataclass(frozen=True)
class Politeness:
    """One request at a time; a short gap between requests; Retry-After and Backoff honoured."""

    spacing_s: float = 0.25
    max_attempts: int = 4
    backoff_base_s: float = 1.0
    backoff_cap_s: float = 20.0


class ZoteroClient:
    """Requests to one library. One at a time (a lock), spaced, with bounded retry for reads.
    A write is sent once: no hidden retry. Only GET, POST and PATCH can be asked for."""

    def __init__(
        self,
        library: str,
        transport: ZoteroTransport,
        *,
        api_key: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
        politeness: Politeness | None = None,
    ) -> None:
        if not _LIBRARY.match(library):
            raise ValueError(f"library must look like 'groups/30' or 'users/123', not {library!r}")
        self.library = library
        self._transport = transport
        self._key = api_key or None
        self._sleep = sleep
        self._p = politeness or Politeness()
        self._lock = threading.RLock()
        self._started = False
        self._backoff = 0.0

    # -- urls and headers -------------------------------------------------------------------

    def url(
        self, path: str, params: list[tuple[str, str]] | None = None, *, root: bool = False
    ) -> str:
        base = f"{BASE_URL}/{path}" if root else f"{BASE_URL}/{self.library}/{path}"
        if not params:
            return base
        return base + "?" + "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params)

    def _headers(self, extra: Mapping[str, str] | None, body: bytes | None) -> dict[str, str]:
        headers = {"Zotero-API-Version": "3", "User-Agent": USER_AGENT}
        if self._key:
            headers["Zotero-API-Key"] = self._key
        if body is not None:
            headers["Content-Type"] = "application/json"
        headers.update(extra or {})
        return headers

    def scrub(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text

    # -- requests ----------------------------------------------------------------------------

    def call(
        self,
        method: str,
        path: str,
        *,
        params: list[tuple[str, str]] | None = None,
        body: bytes | None = None,
        headers: Mapping[str, str] | None = None,
        root: bool = False,
    ) -> ZoteroResponse:
        """One request. A GET is retried within bounds; a POST or PATCH is sent once and its
        answer returned as it is. Any other method is refused before anything is sent."""
        problem = guards.method_problem(method)
        if problem:
            raise MethodRefused(problem)
        url = self.url(path, params, root=root)
        sent = self._headers(headers, body)
        with self._lock:
            if method == "GET":
                return self._get(url, sent)
            self._pace()
            return self._transport.send(method, url, sent, body)

    def _pace(self) -> None:
        if self._backoff:
            self._sleep(self._backoff)
            self._backoff = 0.0
        if self._started:
            self._sleep(self._p.spacing_s)
        self._started = True

    def _wait_for(self, resp: ZoteroResponse, attempt: int) -> float:
        raw = resp.headers.get("retry-after", "")
        try:
            return float(raw)
        except ValueError:
            return float(min(self._p.backoff_base_s * (2**attempt), self._p.backoff_cap_s))

    def _get(self, url: str, headers: Mapping[str, str]) -> ZoteroResponse:
        last = "no attempt was made"
        for attempt in range(self._p.max_attempts):
            self._pace()
            try:
                resp = self._transport.get(url, headers)
            except ZoteroTransportError as exc:
                last = self.scrub(exc.cause)
                if attempt + 1 < self._p.max_attempts and any(c in last for c in _RETRYABLE_CAUSES):
                    self._sleep(min(self._p.backoff_base_s * (2**attempt), self._p.backoff_cap_s))
                    continue
                raise ZoteroError(last) from None
            problem = guards.response_problem(resp.status, resp.body)
            if problem is None:
                self._remember_backoff(resp)
                return resp
            last = problem
            if resp.status in guards.RETRYABLE and attempt + 1 < self._p.max_attempts:
                wait = self._wait_for(resp, attempt)
                if wait > self._p.backoff_cap_s:
                    raise ZoteroError(f"{problem}: Zotero asks to wait {wait:g} s; not waiting")
                self._sleep(wait)
                continue
            raise ZoteroError(f"{problem} after {attempt + 1} attempt(s)")
        raise ZoteroError(last)

    def _remember_backoff(self, resp: ZoteroResponse) -> None:
        raw = resp.headers.get("backoff", "")
        try:
            seconds = float(raw)
        except ValueError:
            return
        if seconds > self._p.backoff_cap_s:
            raise ZoteroError(f"Zotero asks to back off for {seconds:g} s; not waiting")
        self._backoff = seconds

    def get_json(
        self, path: str, params: list[tuple[str, str]] | None = None, *, root: bool = False
    ) -> tuple[int, Mapping[str, str], Any]:
        """(status, headers, parsed body); a 404 gives (404, headers, None)."""
        resp = self.call("GET", path, params=params, root=root)
        if resp.status == 404:
            return 404, resp.headers, None
        try:
            return resp.status, resp.headers, json.loads(resp.body)
        except ValueError:
            raise ZoteroError(f"response is not JSON (HTTP {resp.status})") from None

    def fetch_all(self, path: str, *, page_size: int = 100) -> list[dict[str, Any]]:
        """Every object at `path`, in the order they were added. A listing that returns
        fewer objects than the library reports is an error, not a short answer."""
        out: list[dict[str, Any]] = []
        start, total = 0, None
        while True:
            params = [("format", "json"), ("limit", str(page_size)), ("start", str(start)),
                      ("sort", "dateAdded"), ("direction", "asc")]  # fmt: skip
            status, headers, page = self.get_json(path, params)
            if status == 404:
                raise ZoteroError(f"{path} not found (HTTP 404)")
            if not isinstance(page, list):
                raise ZoteroError("a listing was expected and something else came back")
            raw_total = headers.get("total-results", "")
            total = int(raw_total) if raw_total.isdigit() else None
            out.extend(p for p in page if isinstance(p, dict))
            if not page or total is None or len(out) >= total:
                break
            start += len(page)
        problem = guards.listing_problem(len(out), total)
        if problem:
            raise ZoteroError(problem)
        return out


# -- items to references -----------------------------------------------------------------------


def _extra(data: Mapping[str, Any], name: str) -> str | None:
    for line in str(data.get("extra") or "").splitlines():
        head, _, rest = line.partition(":")
        if head.strip().lower() == name.lower() and rest.strip():
            return rest.strip()
    return None


def _text(value: Any) -> str | None:
    return str(value) if value not in (None, "") else None


def _dashes(s: str) -> str:
    return re.sub(r"\s*(?:--|[\u2013\u2014])\s*", "-", s)


def is_reference(raw: Mapping[str, Any]) -> bool:
    data = raw.get("data") or {}
    return data.get("itemType") not in guards.NON_REFERENCE_TYPES and not data.get("deleted")


def citation_key(raw: Mapping[str, Any]) -> str:
    data = raw["data"]
    return str(data.get("citationKey") or _extra(data, "Citation Key") or data["key"])


def _year(raw: Mapping[str, Any]) -> str | None:
    data = raw["data"]
    found = re.search(r"\b(\d{4})\b", str(data.get("date") or ""))
    if found:
        return found.group(1)
    parsed = re.match(r"(\d{4})", str((raw.get("meta") or {}).get("parsedDate") or ""))
    return parsed.group(1) if parsed else None


def _people(data: Mapping[str, Any]) -> tuple[tuple[Person, ...], bool]:
    people: list[Person] = []
    et_al = False
    for c in data.get("creators") or []:
        if c.get("creatorType") != "author":
            continue
        if "name" in c:
            name = str(c["name"]).strip()
            if name.lower() in _ET_AL:
                et_al = True
            elif name:
                people.append(Person(name))
        elif c.get("lastName") or c.get("firstName"):
            people.append(Person(str(c.get("lastName", "")), str(c.get("firstName", ""))))
    return tuple(people), et_al


def to_reference(raw: Mapping[str, Any]) -> Reference:
    """A Reference from one API item (`is_reference` says whether it is one)."""
    data = raw["data"]
    authors, et_al = _people(data)
    doi = normalise_doi(_text(data.get("DOI")) or _extra(data, "DOI"))
    isbn_all = re.split(r"[\s,;]+", str(data.get("ISBN") or "").strip())
    pages = _text(data.get("pages"))
    return Reference(
        key=citation_key(raw),
        item_type=_ITEM_TYPES.get(str(data.get("itemType")), "other"),
        title=_text(data.get("title")),
        authors=authors,
        year=_year(raw),
        container=next((v for f in _CONTAINER_FIELDS if (v := _text(data.get(f)))), None),
        doi=doi,
        volume=_text(data.get("volume")),
        issue=_text(data.get("issue")),
        pages=_dashes(pages) if pages else None,
        publisher=next((v for f in _PUBLISHER_FIELDS if (v := _text(data.get(f)))), None),
        isbn=isbn_all[0] or None,
        et_al=et_al,
    )


def linked_file_of(children: list[dict[str, Any]]) -> str | None:
    """The path of an item's linked file: a PDF first, else the first one."""
    paths = [
        (c["data"].get("contentType") == "application/pdf", str(c["data"]["path"]))
        for c in children
        if c["data"].get("itemType") == "attachment"
        and c["data"].get("linkMode") == "linked_file"
        and c["data"].get("path")
        and not c["data"].get("deleted")
    ]
    paths.sort(key=lambda p: not p[0])
    return paths[0][1] if paths else None


# -- the port  ---


class ZoteroSource:
    """Reference Source port over the Zotero Web API. Read-only.

    `library` is `groups/<id>` or `users/<id>`; `collection` (a collection key) limits the
    listing and `get` to that collection. A lookup by citation key or DOI uses the complete
    listing, loaded once per source: build a new source for each run.
    """

    name = "zotero"

    def __init__(
        self,
        library: str,
        transport: ZoteroTransport,
        *,
        api_key: str | None = None,
        collection: str | None = None,
        page_size: int = 100,
        sleep: Callable[[float], None] = time.sleep,
        politeness: Politeness | None = None,
    ) -> None:
        if not 1 <= page_size <= 100:
            raise ValueError("page_size must be between 1 and 100")
        if collection is not None and guards.collection_key_problem(collection):
            raise ValueError("collection must be a Zotero collection key")
        self.library = library
        self.collection = collection
        self._page_size = page_size
        self._client = ZoteroClient(
            library, transport, api_key=api_key, sleep=sleep, politeness=politeness
        )
        self._index: list[dict[str, Any]] | None = None

    def _top_path(self) -> str:
        return f"collections/{self.collection}/items/top" if self.collection else "items/top"

    def _load(self) -> list[dict[str, Any]]:
        raw = self._client.fetch_all(self._top_path(), page_size=self._page_size)
        self._index = [i for i in raw if is_reference(i)]
        return self._index

    def _listing(self) -> list[dict[str, Any]]:
        return self._index if self._index is not None else self._load()

    def list_items(self) -> list[Reference]:
        return [to_reference(i) for i in self._load()]

    def _direct(self, key: str) -> dict[str, Any] | None:
        status, _, raw = self._client.get_json(f"items/{key}")
        if status == 404 or not isinstance(raw, dict) or not is_reference(raw):
            return None
        if self.collection and self.collection not in raw["data"].get("collections", []):
            return None
        return raw

    def _find(self, key_or_doi: str) -> dict[str, Any] | None:
        wanted = key_or_doi.strip()
        if guards.KEY_RE.fullmatch(wanted):
            return self._direct(wanted)
        doi = normalise_doi(wanted)
        for raw in self._listing():
            ref_doi = normalise_doi(_text(raw["data"].get("DOI")) or _extra(raw["data"], "DOI"))
            if citation_key(raw) == wanted or (doi is not None and ref_doi == doi):
                return raw
        return None

    def get(self, key_or_doi: str) -> Reference | None:
        raw = self._find(key_or_doi)
        return to_reference(raw) if raw is not None else None

    def locate(self, key: str) -> FileLocation:
        raw = self._find(key)
        if raw is None:
            raise KeyError(key)
        if int((raw.get("meta") or {}).get("numChildren", 0)) == 0:
            return FileLocation(file=None, text=None)
        children = self._client.fetch_all(f"items/{raw['data']['key']}/children")
        return FileLocation(file=linked_file_of(children), text=None)
