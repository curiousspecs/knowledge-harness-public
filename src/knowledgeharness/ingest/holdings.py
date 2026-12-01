"""The holdings index: a snapshot of the reference manager's identifiers, rebuilt and never
patched (ingestion step 15), and the library check made with it before any create (KH-47).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from knowledgeharness.ingest import records
from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.refsource import HoldingsHit, HoldingsIndex, Person, Reference
from knowledgeharness.textnorm import normalise_doi, normalise_title

if TYPE_CHECKING:
    from knowledgeharness.ingest.pipeline import IngestEnv

COLUMNS = (
    "key", "itemType", "title", "creators", "date", "DOI", "ISBN", "arXiv", "url",
    "title_normalised", "collections", "attachments", "extra",
)  # fmt: skip
INDEX_PATH = Path("DERIVED") / "HOLDINGS_IDENTIFIERS.tsv"


def _creators(item: Mapping[str, Any]) -> str:
    out = []
    for c in item.get("creators") or []:
        if c.get("name"):
            out.append(str(c["name"]))
        else:
            kind = "" if c.get("creatorType", "author") == "author" else f" ({c['creatorType']})"
            out.append(f"{c.get('lastName', '')}, {c.get('firstName', '')}{kind}".strip(", "))
    return "; ".join(out)


def _cell(value: object) -> str:
    return str(value or "").replace("\t", " ").replace("\n", " ").strip()


def rebuild_holdings_index(env: IngestEnv, path: Path | None = None) -> Path:
    """Read every top-level item through the gate's guarded reads and write the snapshot to
    `path` (default `DERIVED/HOLDINGS_IDENTIFIERS.tsv` in the data root), replacing it whole.
    The attachments column is the shelved path of each item this harness ingested."""
    path = Path(path) if path else env.data_root / INDEX_PATH
    items = env.gate.connector("ref").list_items()
    shelved = {
        str(r["record_key"]): str(r["shelved_path"])
        for r in records.rows(env.data_root, "ingest_item")
        if r.get("disposition") == "INGESTED" and r.get("record_key") and r.get("shelved_path")
    }
    version = max((int(i.get("version") or 0) for i in items), default=0)
    lines = [
        f"# built: {env.clock.now().isoformat()}",
        f"# Last-Modified-Version: {version} (highest item version read)",
        "\t".join(COLUMNS),
    ]
    for item in sorted(items, key=lambda i: str(i.get("key"))):
        title = _cell(item.get("title"))
        row = {
            "key": item.get("key"), "itemType": item.get("itemType"), "title": title,
            "creators": _creators(item), "date": item.get("date"), "DOI": item.get("DOI"),
            "ISBN": item.get("ISBN"), "arXiv": "", "url": item.get("url"),
            "title_normalised": normalise_title(title),
            "collections": ";".join(item.get("collections") or []),
            "attachments": shelved.get(str(item.get("key")), ""), "extra": item.get("extra"),
        }  # fmt: skip
        lines.append("\t".join(_cell(row[c]) for c in COLUMNS))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return path


def load_holdings(env: IngestEnv) -> HoldingsIndex:
    """Rebuild the snapshot from the reference manager and load it."""
    return HoldingsIndex.load(rebuild_holdings_index(env))


def held_match(index: HoldingsIndex | None, front: FrontMatter) -> HoldingsHit | None:
    """A work the library already holds, by DOI or by title and author."""
    if index is None or not (front.title or front.doi):
        return None
    ref = Reference(
        key="incoming",
        item_type="article",
        title=front.title,
        authors=tuple(Person(a) for a in front.authors),
        year=front.year,
        doi=normalise_doi(front.doi),
    )
    return index.lookup(ref).hit
