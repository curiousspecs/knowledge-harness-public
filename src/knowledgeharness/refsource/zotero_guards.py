"""The Zotero adapter's checks. Each returns a problem, or None when it has no objection.

They are separate module-level functions on purpose, and callers reach them as
`guards.<name>(...)`: the T-KH-44 check switches each one off in turn and the suite must
then fail.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

ALLOWED_METHODS = frozenset({"GET", "POST", "PATCH"})
NON_REFERENCE_TYPES = frozenset({"attachment", "note", "annotation"})
SERVER_MANAGED = frozenset({"key", "version", "deleted", "parentItem", "dateAdded", "dateModified"})
REDACTED_KEYS = frozenset({"abstractNote", "createdByUser", "lastModifiedByUser"})
RETRYABLE = frozenset({429, 500, 502, 503, 504})
MAX_PATH = 255  # a linked path of this length or more is refused

KEY_RE = re.compile(r"[0-9A-Z]{8}")
_WIN_ABS = re.compile(r"^[A-Za-z]:[\\/]")
_UNC = re.compile(r"^\\\\[^\\/]+[\\/][^\\/]+")
_ILLEGAL = re.compile(r'[<>"|?*\x00-\x1f]')

_REASONS = {
    400: "bad request",
    401: "key not accepted",
    403: "forbidden: the library is private or the key has no access",
    409: "conflict: the library is locked",
    412: "precondition failed: the item changed, or the write token was already used",
    413: "request too large",
    428: "version precondition missing",
    429: "rate limited",
    500: "Zotero server error",
    502: "Zotero server error",
    503: "Zotero unavailable",
    504: "Zotero timed out",
}


def method_problem(method: str) -> str | None:
    """The adapter reads, creates and patches. It has no delete: a hard delete is not an
    operation anywhere in the harness (KH-41 as amended)."""
    if method in ALLOWED_METHODS:
        return None
    return f"method {method} is not offered: the harness never deletes from a reference manager"


def response_problem(
    status: int, body: bytes, *, allow_empty: bool = False, allow_404: bool = True
) -> str | None:
    """Is this answer usable? A 404 is an answer for a read; any other non-2xx status, and an
    empty body where one is expected, is a failure with its cause, never an empty result."""
    if status == 404 and allow_404:
        return None
    if status >= 300 or status < 200:
        return f"HTTP {status} ({_REASONS.get(status, 'unexpected status')})"
    if not body and not allow_empty:
        return f"empty response body (HTTP {status})"
    return None


def listing_problem(received: int, total: int | None) -> str | None:
    """A listing is complete only when every item the library reports came back."""
    if total is None:
        return "incomplete listing: no total-results header, so completeness cannot be checked"
    if received != total:
        return f"incomplete listing: received {received} of {total} items"
    return None


def item_problem(item: Any) -> str | None:
    """What `create_item` will not send: a standalone attachment or note, a trashed or keyed
    item, a child, or a collection that is not a collection key."""
    if not isinstance(item, Mapping):
        return "item must be a mapping of Zotero fields"
    kind = item.get("itemType")
    if not isinstance(kind, str) or not kind:
        return "itemType is required"
    if kind in NON_REFERENCE_TYPES:
        return f"a standalone {kind} is never created; files are attached with attach_linked_file"
    forbidden = sorted(SERVER_MANAGED & set(item))
    if forbidden:
        return f"fields set by Zotero cannot be written: {', '.join(forbidden)}"
    collections = item.get("collections", [])
    if not isinstance(collections, list):
        return "collections must be a list of collection keys"
    for collection in collections:
        problem = collection_key_problem(collection)
        if problem:
            return problem
    return None


def collection_key_problem(collection: Any) -> str | None:
    if not isinstance(collection, str) or not KEY_RE.fullmatch(collection):
        return "a collection is named by its Zotero key (8 characters), not by its name"
    return None


def attach_path_problem(path: Any) -> str | None:
    """A linked file is an absolute path that is legal and shorter than 255 characters."""
    if not isinstance(path, str) or not path:
        return "a path is required"
    if len(path) >= MAX_PATH:
        return f"path is {len(path)} characters; {MAX_PATH} or more is refused"
    if _ILLEGAL.search(path):
        return "path holds a character that is illegal in a file name"
    if not (_WIN_ABS.match(path) or _UNC.match(path) or path.startswith("/")):
        return "a linked file needs an absolute path"
    body = path[2:] if _WIN_ABS.match(path) else path
    if ":" in body:
        return "path holds a character that is illegal in a file name"
    if ".." in re.split(r"[\\/]", path):
        return "path may not contain a '..' segment"
    return None


def write_problem(result: Mapping[str, Any], submitted: int) -> str | None:
    """Zotero answers a multi-object write with HTTP 200 and a `failed` section. A write is
    done only when every object is in `successful`."""
    failed = result.get("failed") or {}
    if failed:
        parts = [f"object {i}: {f.get('message', 'refused')}" for i, f in sorted(failed.items())]
        return "Zotero refused the write: " + "; ".join(parts)
    got = len(result.get("successful") or {})
    if got != submitted:
        return f"Zotero accepted {got} of {submitted} objects"
    return None


def precondition_headers(version: int) -> dict[str, str]:
    """An update names the version it read, so a change made in between is a conflict."""
    return {"If-Unmodified-Since-Version": str(version)}


def extra_scopes(access: Mapping[str, Any], library: str, user_id: int | None) -> list[str]:
    """The scopes a key holds beyond read and write on the one library the adapter is for."""
    kind, _, ident = library.partition("/")
    user = access.get("user") or {}
    groups = access.get("groups") or {}
    extra: set[str] = set()
    if user.get("files"):
        extra.add("files")
    if user.get("notes"):
        extra.add("notes")
    if kind == "groups":
        if user.get("library"):
            extra.add("user-library.read")
        if user.get("write"):
            extra.add("user-library.write")
        for gid, grant in groups.items():
            if not isinstance(grant, Mapping):
                continue
            tag = "all-groups" if gid == "all" else "other-groups"
            if gid == ident:
                continue
            if grant.get("library"):
                extra.add(f"{tag}.read")
            if grant.get("write"):
                extra.add(f"{tag}.write")
    else:
        for grant in groups.values():
            if isinstance(grant, Mapping):
                if grant.get("library"):
                    extra.add("groups.read")
                if grant.get("write"):
                    extra.add("groups.write")
    return sorted(extra)


def redact(value: Any) -> tuple[Any, list[str]]:
    """A copy of a response body without the members' names and publishers' abstracts
    (neither is read by the adapter), and the list of keys that were removed."""
    removed: list[str] = []

    def walk(node: Any) -> Any:
        if isinstance(node, dict):
            out = {}
            for k, v in node.items():
                if k in REDACTED_KEYS:
                    removed.append(k)
                    continue
                out[k] = walk(v)
            return out
        if isinstance(node, list):
            return [walk(v) for v in node]
        return node

    return walk(value), removed
