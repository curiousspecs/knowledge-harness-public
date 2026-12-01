"""A recording stand-in for api.zotero.org (increment Z). It opens no socket.

`FakeZotero` is a Zotero-shaped library in memory with the same routes, headers and status
codes the Web API v3 uses for the calls the adapter makes. Every request is recorded; a
DELETE is recorded and then fails the test, because the adapter must never send one.
Real response shapes are checked separately against the recordings in `fixtures/zotero-01`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from knowledgeharness.refsource import Reference
from knowledgeharness.refsource.zotero_http import ZoteroResponse

KEY_RE = re.compile(r"^[0-9A-Z]{8}$")
_JSON = "application/json"
_TYPE_OF = {"article": "journalArticle", "book": "book", "chapter": "bookSection",
            "report": "report", "other": "webpage"}  # fmt: skip
_VALID_FIELDS: dict[str, frozenset[str]] = {
    "book": frozenset(
        {"title", "creators", "date", "publisher", "place", "ISBN", "DOI", "citationKey",
         "extra", "url", "language", "tags", "collections", "relations", "volume", "series",
         "abstractNote"}
    ),
    "journalArticle": frozenset(
        {"title", "creators", "date", "publicationTitle", "volume", "issue", "pages", "DOI",
         "citationKey", "extra", "url", "language", "tags", "collections", "relations",
         "abstractNote", "ISSN"}
    ),
    "bookSection": frozenset(
        {"title", "creators", "date", "bookTitle", "publisher", "pages", "DOI", "citationKey",
         "extra", "url", "language", "tags", "collections", "relations", "ISBN"}
    ),
    "report": frozenset(
        {"title", "creators", "date", "institution", "pages", "DOI", "citationKey", "extra",
         "url", "language", "tags", "collections", "relations"}
    ),
    "audioRecording": frozenset(
        {"title", "creators", "date", "runningTime", "place", "label", "volume", "language",
         "abstractNote", "audioRecordingFormat", "seriesTitle", "ISBN", "url", "extra", "tags",
         "collections", "relations", "citationKey"}
    ),
    "videoRecording": frozenset(
        {"title", "creators", "date", "runningTime", "place", "studio", "volume", "language",
         "abstractNote", "videoRecordingFormat", "seriesTitle", "ISBN", "url", "extra", "tags",
         "collections", "relations", "citationKey"}
    ),
    "webpage": frozenset(
        {"title", "creators", "date", "websiteTitle", "url", "citationKey", "extra", "language",
         "tags", "collections", "relations"}
    ),
}  # fmt: skip


@dataclass(frozen=True)
class Req:
    method: str
    url: str
    headers: Mapping[str, str]
    body: bytes | None

    @property
    def json(self) -> Any:
        return json.loads(self.body.decode("utf-8")) if self.body else None

    @property
    def path(self) -> str:
        return urlparse(self.url).path


def raw_item(
    key: str, item_type: str, *, version: int = 1, num_children: int = 0, **fields: Any
) -> dict[str, Any]:
    """An item as the API returns it: envelope with `meta`, and `data`."""
    data: dict[str, Any] = {
        "key": key, "version": version, "itemType": item_type, "tags": [], "collections": [],
        "relations": {}, "dateAdded": "2026-01-01T00:00:00Z",
        "dateModified": "2026-01-01T00:00:00Z",
    }  # fmt: skip
    data.update(fields)
    return {
        "key": key,
        "version": version,
        "library": {"type": "group", "id": 30, "name": "fake"},
        "links": {},
        "meta": {"numChildren": num_children},
        "data": data,
    }


def reference_to_raw(ref: Reference, key: str) -> dict[str, Any]:
    """The Zotero rendering of a Reference, written independently of the adapter's reader."""
    item_type = _TYPE_OF.get(ref.item_type, "webpage")
    creators: list[dict[str, str]] = [
        {"creatorType": "author", "firstName": p.given, "lastName": p.family}
        if p.given
        else {"creatorType": "author", "name": p.family}
        for p in ref.authors
    ]
    if ref.et_al:
        creators.append({"creatorType": "author", "name": "et al."})
    fields: dict[str, Any] = {"title": ref.title or "", "creators": creators,
                              "date": ref.year or "", "citationKey": ref.key}  # fmt: skip
    if item_type == "journalArticle":
        fields["publicationTitle"] = ref.container or ""
    elif item_type == "bookSection":
        fields["bookTitle"] = ref.container or ""
    elif ref.container is not None:
        fields["websiteTitle"] = ref.container
    for name, value in (("DOI", ref.doi), ("volume", ref.volume), ("issue", ref.issue),
                        ("pages", ref.pages), ("ISBN", ref.isbn)):  # fmt: skip
        if value is not None:
            fields[name] = value
    if ref.publisher is not None:
        fields["institution" if item_type == "report" else "publisher"] = ref.publisher
    return raw_item(key, item_type, **fields)


def library_of(refs: Iterable[Reference], *, library: str = "groups/30") -> FakeZotero:
    fake = FakeZotero(library)
    for i, ref in enumerate(refs, start=1):
        fake.add(reference_to_raw(ref, f"ITEM{i:04d}"))
    return fake


@dataclass
class FakeZotero:
    library: str = "groups/30"
    items: dict[str, dict[str, Any]] = field(default_factory=dict)
    collections: dict[str, dict[str, Any]] = field(default_factory=dict)
    key_access: dict[str, Any] | None = None  # what /keys/current reports; None = no such key
    private: bool = False
    version: int = 100
    requests: list[Req] = field(default_factory=list)
    # fault injection
    total_override: int | None = None
    fail: dict[tuple[str, str], tuple[int, bytes]] = field(default_factory=dict)
    before_patch: Callable[[FakeZotero, str], None] | None = None
    drop_collection_on_patch: bool = False
    _tokens: set[str] = field(default_factory=set)
    _next: int = 0

    # -- setup -----------------------------------------------------------------------------

    def add(self, item: dict[str, Any]) -> dict[str, Any]:
        self.items[item["key"]] = item
        return item

    def add_collection(self, key: str, name: str, parent: str | None = None) -> None:
        self.collections[key] = {
            "key": key, "version": 1,
            "data": {"key": key, "version": 1, "name": name, "parentCollection": parent or False},
            "meta": {"numCollections": 0, "numItems": 0},
        }  # fmt: skip

    # -- the recording ---------------------------------------------------------------------

    def writes(self) -> list[Req]:
        return [r for r in self.requests if r.method != "GET"]

    def gets(self) -> list[Req]:
        return [r for r in self.requests if r.method == "GET"]

    # -- transport ---------------------------------------------------------------------------

    def get(self, url: str, headers: Mapping[str, str] | None = None) -> ZoteroResponse:
        return self._handle("GET", url, headers or {}, None)

    def send(
        self,
        method: str,
        url: str,
        headers: Mapping[str, str] | None = None,
        body: bytes | None = None,
    ) -> ZoteroResponse:
        return self._handle(method, url, headers or {}, body)

    @staticmethod
    def _resp(status: int, body: Any = b"", headers: Mapping[str, str] | None = None,
              ctype: str = _JSON) -> ZoteroResponse:  # fmt: skip
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        return ZoteroResponse(status, {"content-type": ctype, **(headers or {})}, raw)

    def _handle(
        self, method: str, url: str, headers: Mapping[str, str], body: bytes | None
    ) -> ZoteroResponse:
        req = Req(method, url, {k.lower(): v for k, v in headers.items()}, body)
        self.requests.append(req)
        if method == "DELETE":
            raise AssertionError(f"a DELETE reached Zotero: {url}")
        injected = self.fail.get((method, req.path))
        if injected is not None:
            return self._resp(injected[0], injected[1])
        path = req.path.strip("/")
        query = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
        if path == "keys/current":
            return self._keys(req)
        if not path.startswith(self.library + "/"):
            return self._resp(404, b"Library does not exist", ctype="text/html")
        if self.private and "zotero-api-key" not in req.headers:
            return self._resp(403, b"Forbidden", ctype="text/html")
        rest = path[len(self.library) + 1 :]
        return self._route(method, rest, query, req)

    def _keys(self, req: Req) -> ZoteroResponse:
        if "zotero-api-key" not in req.headers or self.key_access is None:
            return self._resp(403, b"Forbidden", ctype="text/html")
        return self._resp(200, {"key": "x", "userID": 1, "access": self.key_access})

    def _route(self, method: str, rest: str, query: dict[str, str], req: Req) -> ZoteroResponse:
        m = re.fullmatch(r"(?:collections/([0-9A-Z]{8})/)?items/top", rest)
        if method == "GET" and m:
            return self._list(m.group(1), query)
        m = re.fullmatch(r"items/([0-9A-Z]{8})", rest)
        if m and method == "GET":
            item = self.items.get(m.group(1))
            if item is None:
                return self._resp(404, b"Item does not exist", ctype="text/html")
            return self._resp(200, item, {"last-modified-version": str(self.version)})
        if m and method == "PATCH":
            return self._patch(m.group(1), req)
        m = re.fullmatch(r"items/([0-9A-Z]{8})/children", rest)
        if method == "GET" and m:
            kids = self._children(m.group(1))
            return self._resp(200, kids, {"total-results": str(len(kids)),
                                          "last-modified-version": str(self.version)})  # fmt: skip
        m = re.fullmatch(r"collections/([0-9A-Z]{8})", rest)
        if method == "GET" and m:
            col = self.collections.get(m.group(1))
            if col is None:
                return self._resp(404, b"Collection not found", ctype="text/html")
            return self._resp(200, col)
        if method == "GET" and rest == "collections":
            cols = list(self.collections.values())
            return self._resp(200, cols, {"total-results": str(len(cols))})
        if method == "POST" and rest == "items":
            return self._post_items(req)
        return self._resp(400, b"unsupported by the fake: " + rest.encode(), ctype="text/plain")

    def _children(self, key: str) -> list[dict[str, Any]]:
        return [i for i in self.items.values() if i["data"].get("parentItem") == key]

    def _top(self, collection: str | None) -> list[dict[str, Any]]:
        out = []
        for item in self.items.values():
            data = item["data"]
            if data.get("parentItem") or data.get("deleted"):
                continue
            if data["itemType"] in ("attachment", "note", "annotation"):
                continue
            if collection and collection not in data.get("collections", []):
                continue
            out.append(item)
        return out

    def _list(self, collection: str | None, query: dict[str, str]) -> ZoteroResponse:
        if collection and collection not in self.collections:
            return self._resp(404, b"Collection not found", ctype="text/html")
        every = self._top(collection)
        start, limit = int(query.get("start", "0")), int(query.get("limit", "25"))
        page = every[start : start + limit]
        total = self.total_override if self.total_override is not None else len(every)
        return self._resp(200, page, {"total-results": str(total),
                                      "last-modified-version": str(self.version)})  # fmt: skip

    # -- writes ---------------------------------------------------------------------------------

    def _post_items(self, req: Req) -> ZoteroResponse:
        token = req.headers.get("zotero-write-token")
        if not token:
            return self._resp(400, b"Zotero-Write-Token missing", ctype="text/plain")
        if token in self._tokens:
            return self._resp(412, b"Write token already used", ctype="text/plain")
        self._tokens.add(token)
        payload = req.json
        successful: dict[str, Any] = {}
        failed: dict[str, Any] = {}
        for i, obj in enumerate(payload):
            problem = self._validate(obj)
            if problem:
                failed[str(i)] = {"key": "", "code": 400, "message": problem}
                continue
            self._next += 1
            key = f"NEW{self._next:05d}"
            self.version += 1
            data = {"key": key, "version": self.version, "tags": [], "collections": [],
                    "relations": {}, **obj}  # fmt: skip
            item = {"key": key, "version": self.version, "library": {"type": "group", "id": 30},
                    "links": {}, "meta": {"numChildren": 0}, "data": data}  # fmt: skip
            self.items[key] = item
            parent = self.items.get(str(obj.get("parentItem")))
            if parent is not None:
                parent["meta"]["numChildren"] += 1
            successful[str(i)] = item
        success = {k: v["key"] for k, v in successful.items()}
        body = {"successful": successful, "success": success, "unchanged": {}, "failed": failed}
        return self._resp(200, body, {"last-modified-version": str(self.version)})

    def _validate(self, obj: dict[str, Any]) -> str | None:
        kind = obj.get("itemType")
        if kind == "attachment":
            if obj.get("parentItem") not in self.items:
                return "parentItem not found"
            return None
        if kind not in _VALID_FIELDS:
            return f"'{kind}' is not a valid item type"
        for name in obj:
            if name != "itemType" and name not in _VALID_FIELDS[kind]:
                return f"'{name}' is not a valid field for type {kind}"
        return None

    def _patch(self, key: str, req: Req) -> ZoteroResponse:
        item = self.items.get(key)
        if item is None:
            return self._resp(404, b"Item does not exist", ctype="text/html")
        if self.before_patch:
            self.before_patch(self, key)
        sent = req.headers.get("if-unmodified-since-version")
        if sent is None:
            return self._resp(428, b"If-Unmodified-Since-Version not provided", ctype="text/plain")
        if int(sent) != item["data"]["version"]:
            return self._resp(412, b"Item has changed since specified version", ctype="text/plain")
        changes = dict(req.json)
        if self.drop_collection_on_patch:
            changes.pop("collections", None)
        self.version += 1
        item["data"].update(changes)
        item["data"]["version"] = item["version"] = self.version
        return self._resp(204, b"", {"last-modified-version": str(self.version)})


def parse_url(url: str) -> tuple[str, dict[str, str]]:
    parts = urlparse(url)
    return unquote(parts.path), {k: v[0] for k, v in parse_qs(parts.query).items()}
