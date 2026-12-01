"""GATE-RECEIPT: the reference manager is read back after a write and compared with what was
meant to be written (ingestion step 12). Four arms per item:

- record: the item exists, is not in the trash, has the title written and the collection asked for;
- attachment: it has the shelved path as its linked file, and that path resolves on disk;
- shelf: the file at the shelf has the bytes of the file deposited;
- residue: the original is still in the deposit (the harness never deletes), so it is listed.

An arm that is not `ok` is a failure the report leads with; it is never reported as landed.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Expected:
    record_key: str
    title: str
    item_type: str
    collection: str | None
    shelved_path: Path
    sha256: str


@dataclass
class Receipt:
    rcpt_id: str
    record_key: str
    arms: dict[str, str] = field(default_factory=dict)
    title: str | None = None
    problems: list[str] = field(default_factory=list)


def arm_problems(expected: Expected, item: Mapping[str, Any] | None) -> dict[str, str]:
    """Each arm's result: `ok`, or what differs. Residue always says what is left behind."""
    arms: dict[str, str] = {}
    if item is None:
        arms["record"] = "the reference manager does not show the item"
    elif item.get("deleted"):
        arms["record"] = "the item is in the trash"
    elif item.get("title") != expected.title or item.get("itemType") != expected.item_type:
        arms["record"] = f"the manager shows {item.get('itemType')!r} {item.get('title')!r}"
    elif expected.collection and expected.collection not in (item.get("collections") or []):
        arms["record"] = f"not in collection {expected.collection}"
    else:
        arms["record"] = "ok"
    linked = list((item or {}).get("linked_files") or [])
    if linked != [str(expected.shelved_path)]:
        arms["attachment"] = f"linked files are {linked}, not the shelved path"
    elif not Path(linked[0]).is_file():
        arms["attachment"] = "the linked path does not resolve on disk"
    else:
        arms["attachment"] = "ok"
    try:
        found = hashlib.sha256(expected.shelved_path.read_bytes()).hexdigest()
    except OSError as exc:
        found = f"unreadable: {exc}"
    arms["shelf"] = (
        "ok" if found == expected.sha256 else "the shelved file differs from the deposit"
    )
    arms["residue"] = "original left in the deposit (the harness never deletes)"
    return arms


def failures(arms: Mapping[str, str]) -> list[str]:
    return [
        f"receipt {arm}: {what}" for arm, what in arms.items() if arm != "residue" and what != "ok"
    ]
