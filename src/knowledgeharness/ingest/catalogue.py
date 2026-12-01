"""The catalogue record for a shelved work, from what the file says about itself, and the
collection it goes into. Nothing here writes: the pipeline sends each result through the
Write Gate as `ref.create_item`, `ref.attach_linked_file` and `ref.add_to_collection`."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.ingest.pdfdoc import Document


def _creators(front: FrontMatter) -> list[dict[str, str]]:
    out = []
    for i, family in enumerate(front.authors):
        given = front.givens[i] if i < len(front.givens) else ""
        person = {"creatorType": "author", "lastName": family}
        out.append(
            {**person, "firstName": given} if given else {"creatorType": "author", "name": family}
        )
    return out


def zotero_item(
    doc: Document, front: FrontMatter, *, verdict: str, ingested_on: str
) -> dict[str, Any]:
    """The item as Zotero names its fields. An EPUB is a book; a PDF that states a venue is a
    journal article; any other PDF with a title is a report."""
    layer = "none; text read by OCR" if doc.ocr else (doc.layer.band if doc.layer else "none")
    extra = (
        f"Ingested {ingested_on}; identity {verdict} (from the file's own front matter); "
        f"sha256 {doc.sha256}; text layer {layer}"
    )
    item: dict[str, Any] = {"title": front.title, "creators": _creators(front), "extra": extra}
    if front.year:
        item["date"] = front.year
    if doc.kind == "epub":
        return {"itemType": "book", **item}
    if front.venue:
        item["itemType"] = "journalArticle"
        item["publicationTitle"] = front.venue
        for key, value in (
            ("volume", front.volume),
            ("issue", front.issue),
            ("pages", front.pages),
        ):
            if value:
                item[key] = value
    else:
        item["itemType"] = "report"
    if front.doi:
        item["DOI"] = front.doi
    return item


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "unsorted"


def shelf_for(topic: str | None) -> str:
    """The folder under the sources tree: `indexed/<topic>`."""
    return f"indexed/{_slug(topic)}" if topic else "indexed/unsorted"


def collection_key(topic: str | None, collections: Iterable[Mapping[str, Any]]) -> str | None:
    """The key of the existing collection whose name or path is the topic. None when there is
    none: a headless run files into what exists and never creates structure."""
    if not topic:
        return None
    want = topic.casefold().strip()
    for col in collections:
        if want in (str(col.get("name", "")).casefold(), str(col.get("path", "")).casefold()):
            return str(col["key"])
    return None
