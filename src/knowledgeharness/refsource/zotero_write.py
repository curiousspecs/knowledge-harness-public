"""The Zotero connector for the Write Gate (increment Z): the four writes ingestion needs
(create item, attach a linked file, add to a collection, move to trash) and the reads the
gate uses to read each write back.

This object is handed to `WriteGate.start` and to nothing else. The gate gives callers a
guarded handle on it, on which each write needs a one-time plan token; the raw connector is
never exported from the package. There is no delete here, hard or otherwise: the only way an
item leaves the library's view is `trash_item`, which sets Zotero's own trash flag.

Every method takes keyword arguments, the way the gate calls it.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Mapping
from typing import Any

from knowledgeharness.refsource import zotero_guards as guards
from knowledgeharness.refsource.zotero import (
    Politeness,
    ZoteroClient,
    ZoteroError,
)
from knowledgeharness.refsource.zotero_http import (
    ZoteroResponse,
    ZoteroTransport,
    ZoteroTransportError,
)

# What this connector offers: the gate pins the digest of this list (docs/21 section 3.5).
ZOTERO_OPERATIONS = (
    "add_to_collection",
    "attach_linked_file",
    "create_item",
    "get_item",
    "list_collections",
    "list_items",
    "token_scopes",
    "trash_item",
)

_CONTENT_TYPES = {
    "pdf": "application/pdf", "epub": "application/epub+zip", "txt": "text/plain",
    "html": "text/html", "htm": "text/html", "md": "text/markdown", "djvu": "image/vnd.djvu",
    "mobi": "application/x-mobipocket-ebook",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}  # fmt: skip


class ZoteroWriteError(ZoteroError):
    """A write did not happen. Nothing is retried; the gate records the error."""


class ZoteroConflict(ZoteroWriteError):
    """The item changed after it was read (HTTP 412): nothing was written."""


def scopes_from_access(
    access: Mapping[str, Any], library: str, *, user_id: int | None = None
) -> list[str]:
    """Token scopes in the profile's vocabulary from what `/keys/current` reports: read and
    write on this library as `library.read` and `library.write`, and a name for everything
    the key can do beyond that (the profile refuses a key wider than it allows)."""
    kind, _, ident = library.partition("/")
    user = access.get("user") or {}
    groups = access.get("groups") or {}
    if kind == "groups":
        grants = [groups.get(ident) or {}, groups.get("all") or {}]
        read = any(g.get("library") for g in grants)
        write = any(g.get("write") for g in grants)
    else:
        read, write = bool(user.get("library")), bool(user.get("write"))
    base = (["library.read"] if read else []) + (["library.write"] if write else [])
    return base + guards.extra_scopes(access, library, user_id)


def _flat(raw: Mapping[str, Any], linked_files: list[str] | None = None) -> dict[str, Any]:
    """An API item as one flat record: Zotero's own field names, `deleted` as a bool and,
    when the children were read, `linked_files`."""
    out: dict[str, Any] = dict(raw["data"])
    out["deleted"] = bool(out.get("deleted"))
    out.setdefault("collections", [])
    if linked_files is not None:
        out["linked_files"] = linked_files
    return out


def _basename(path: str) -> str:
    return path.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]


class ZoteroConnector:
    """Reads and the four writes against one library, with a key that may write."""

    def __init__(
        self,
        library: str,
        transport: ZoteroTransport,
        *,
        api_key: str | None = None,
        sleep: Callable[[float], None] = time.sleep,
        politeness: Politeness | None = None,
        randbytes: Callable[[int], bytes] = os.urandom,
    ) -> None:
        self.library = library
        self._client = ZoteroClient(
            library, transport, api_key=api_key, sleep=sleep, politeness=politeness
        )
        self._has_key = bool(api_key)
        self._randbytes = randbytes

    # -- the manifest and the key  ---

    def list_operations(self) -> list[str]:
        return list(ZOTERO_OPERATIONS)

    def token_scopes(self) -> list[str]:
        """What the key can do, read back from Zotero. With no key: public read only."""
        if not self._has_key:
            return ["library.read"]
        status, _, body = self._client.get_json("keys/current", root=True)
        if status == 404 or not isinstance(body, dict) or not isinstance(body.get("access"), dict):
            raise ZoteroError("the key's access could not be read back from Zotero")
        user_id = body.get("userID")
        return scopes_from_access(
            body["access"], self.library, user_id=user_id if isinstance(user_id, int) else None
        )

    # -- reads  ---

    def _raw(self, key: str) -> dict[str, Any] | None:
        if not guards.KEY_RE.fullmatch(key):
            return None
        status, _, raw = self._client.get_json(f"items/{key}")
        return raw if status != 404 and isinstance(raw, dict) else None

    def get_item(self, key: str) -> dict[str, Any] | None:
        """The item as one flat record, with the paths of its linked files; None if absent."""
        raw = self._raw(key)
        if raw is None:
            return None
        paths: list[str] = []
        if int((raw.get("meta") or {}).get("numChildren", 0)) > 0:
            paths = self._linked_paths(key)
        return _flat(raw, paths)

    def _linked_paths(self, key: str) -> list[str]:
        kids = self._client.fetch_all(f"items/{key}/children")
        return [
            str(k["data"]["path"])
            for k in kids
            if k["data"].get("itemType") == "attachment"
            and k["data"].get("linkMode") == "linked_file"
            and k["data"].get("path")
            and not k["data"].get("deleted")
        ]

    def list_items(self) -> list[dict[str, Any]]:
        return [_flat(i) for i in self._client.fetch_all("items/top") if _is_regular(i)]

    def list_collections(self) -> list[dict[str, Any]]:
        raw = self._client.fetch_all("collections")
        names = {c["key"]: c["data"] for c in raw}

        def path_of(key: str) -> str:
            data = names[key]
            parent = data.get("parentCollection")
            return f"{path_of(parent)}/{data['name']}" if parent in names else str(data["name"])

        return [
            {
                "key": c["key"],
                "name": c["data"]["name"],
                "parent": c["data"].get("parentCollection") or None,
                "path": path_of(c["key"]),
            }
            for c in raw
        ]

    # -- writes (each reachable only through the gate's plan token)  ---

    def _write(
        self,
        method: str,
        path: str,
        payload: Any,
        headers: Mapping[str, str],
    ) -> ZoteroResponse:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            return self._client.call(method, path, body=body, headers=headers)
        except ZoteroTransportError as exc:
            raise ZoteroWriteError(self._client.scrub(exc.cause)) from None

    def _checked(self, resp: ZoteroResponse, *, allow_empty: bool) -> None:
        problem = guards.response_problem(
            resp.status, resp.body, allow_empty=allow_empty, allow_404=False
        )
        if problem:
            cls = ZoteroConflict if resp.status == 412 else ZoteroWriteError
            raise cls(problem)

    def _post_objects(self, objects: list[dict[str, Any]]) -> dict[str, Any]:
        token = self._randbytes(16).hex()
        resp = self._write("POST", "items", objects, {"Zotero-Write-Token": token})
        self._checked(resp, allow_empty=False)
        try:
            result = json.loads(resp.body)
        except ValueError:
            raise ZoteroWriteError(f"response is not JSON (HTTP {resp.status})") from None
        problem = guards.write_problem(result, len(objects))
        if problem:
            raise ZoteroWriteError(problem)
        return dict(result)

    def _patch(self, key: str, version: int, changes: dict[str, Any]) -> None:
        headers = guards.precondition_headers(version)
        resp = self._write("PATCH", f"items/{key}", changes, headers)
        self._checked(resp, allow_empty=True)

    def _item_for_write(self, key: str) -> dict[str, Any]:
        if not guards.KEY_RE.fullmatch(str(key)):
            raise ZoteroWriteError("an item is named by its Zotero key (8 characters)")
        raw = self._raw(key)
        if raw is None:
            raise ZoteroWriteError(f"item {key} not found")
        return raw

    def create_item(self, item: Mapping[str, Any]) -> dict[str, Any]:
        problem = guards.item_problem(item)
        if problem:
            raise ZoteroWriteError(problem)
        result = self._post_objects([dict(item)])
        key = str(result["success"]["0"])
        return {"key": key, "id": key, "version": result["successful"]["0"].get("version")}

    def attach_linked_file(self, key: str, path: str) -> dict[str, Any]:
        problem = guards.attach_path_problem(path)
        if problem:
            raise ZoteroWriteError(problem)
        parent = self._item_for_write(key)
        data = parent["data"]
        if data.get("itemType") in guards.NON_REFERENCE_TYPES:
            raise ZoteroWriteError(
                "a file is attached to a reference, not to an attachment or note"
            )
        if data.get("deleted"):
            raise ZoteroWriteError(f"item {key} is in the trash")
        if int((parent.get("meta") or {}).get("numChildren", 0)) > 0 and path in self._linked_paths(
            key
        ):
            return {"key": key, "id": key}
        ext = _basename(path).rsplit(".", 1)[-1].lower() if "." in _basename(path) else ""
        self._post_objects(
            [
                {
                    "itemType": "attachment",
                    "parentItem": key,
                    "linkMode": "linked_file",
                    "title": _basename(path),
                    "path": path,
                    "contentType": _CONTENT_TYPES.get(ext, "application/octet-stream"),
                    "tags": [],
                }
            ]
        )
        return {"key": key, "id": key}

    def add_to_collection(self, key: str, collection: str) -> dict[str, Any]:
        problem = guards.collection_key_problem(collection)
        if problem:
            raise ZoteroWriteError(problem)
        item = self._item_for_write(key)
        status, _, found = self._client.get_json(f"collections/{collection}")
        if status == 404 or not isinstance(found, dict):
            raise ZoteroWriteError(f"collection {collection} not found")
        have = list(item["data"].get("collections") or [])
        if collection not in have:
            self._patch(key, int(item["data"]["version"]), {"collections": [*have, collection]})
        return {"key": key, "id": key}

    def trash_item(self, key: str) -> dict[str, Any]:
        item = self._item_for_write(key)
        if not item["data"].get("deleted"):
            self._patch(key, int(item["data"]["version"]), {"deleted": 1})
        return {"key": key, "id": key}


def _is_regular(raw: Mapping[str, Any]) -> bool:
    data = raw.get("data") or {}
    return data.get("itemType") not in guards.NON_REFERENCE_TYPES and not data.get("deleted")
