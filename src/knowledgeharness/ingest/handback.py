"""A finished OCR file goes back to ingestion (increment I2, docs/spec/ocr.md "Handing back").

When the OCR queue has read a file (`ocr_complete` or `ocr_suspect`), ingestion picks up the
sidecar the OCR run wrote and continues the file through the gates it has not passed: identity
from the OCR'd first page, the library check, the name and the shelf, the shelving of the file and
its sidecar, the catalogue record, the receipt. The result is one more `ingest_item` record for
the file (marked `from_ocr`), and the ingestion report lists it from there. Nothing waits for an
answer (D34): a file that passes is shelved and catalogued in the same call.

The deposit's copy of the file is the one shelved; the harness deletes nothing.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from typing import Any

from knowledgeharness.ingest import (
    dedup,
    holdings,
    identity,
    manifest,
    pdfdoc,
    queue,
    records,
)
from knowledgeharness.ingest import front as frontmatter
from knowledgeharness.ingest.extract import delimiter_problem
from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.ingest.pipeline import (
    DepositResult,
    IngestEnv,
    ItemResult,
    _ingest_one,
    _item_row,
    _mark,
    _Plan,
    _shelve_plan,
)

READY = ("ocr_complete", "ocr_suspect")
HELD = "HELD-OCR"


def ready_for_handback(entry: dict[str, Any]) -> bool:
    """The OCR run finished this file and ingestion has not taken it up yet."""
    return entry.get("status") in READY and not entry.get("handed_back_at")


def sidecar_problem(folder: Path, doc: Document, page_count: int) -> str | None:
    """Why the OCR sidecar cannot be trusted for this file, or None."""
    try:
        meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
        text = (folder / "text.txt").read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return f"the OCR sidecar cannot be read: {exc}"
    if meta.get("source_sha256") != doc.sha256:
        return "the OCR sidecar was made from other bytes than the file in the deposit"
    if meta.get("ocr") is not True:
        return "the sidecar is not an OCR sidecar"
    return delimiter_problem(text, page_count)


def hand_back_done(env: IngestEnv) -> bool:
    """A file whose writes were sent is done; one whose writes were only planned stays in the
    queue for a run that has a write key."""
    return env.send


def ocr_flags(meta: dict[str, Any]) -> list[str]:
    """What the reader of the report must look at: a suspect file says which verdicts made it so."""
    if meta.get("file_status") != "ocr_suspect":
        return []
    verdicts = ", ".join(f"{k} {v}" for k, v in sorted(dict(meta.get("verdicts", {})).items()))
    return [f"ocr_suspect: page verdicts {verdicts}"]


def _pages_of(text: str) -> tuple[str, ...]:
    parts = re.split(r"^===== PAGE \d+ =====$", text, flags=re.M)
    return tuple(chunk.strip("\n") for chunk in parts[1:])


def _last_claim(env: IngestEnv, sha256: str) -> str | None:
    claims = [
        r.get("claim_id")
        for r in records.rows(env.data_root, "ingest_item")
        if r.get("sha256") == sha256 and r.get("claim_id")
    ]
    return str(claims[-1]) if claims else None


def _handle(entry: dict[str, Any], extracts_root: Path, env: IngestEnv) -> tuple[ItemResult, str]:
    path = Path(str(entry.get("path", "")))
    doc = pdfdoc.load_document(path)
    item = ItemResult(path.name, str(entry["sha256"]), doc.kind, from_ocr=True)
    claim = _last_claim(env, item.sha256)
    if doc.sha256 != item.sha256:
        _mark(
            item, HELD, "the file in the deposit is not the file that was read (its bytes changed)"
        )
        return item, claim or ""
    folder = Path(extracts_root) / path.stem
    problem = sidecar_problem(folder, doc, doc.page_count)
    if problem:
        _mark(item, HELD, problem)
        return item, claim or ""
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    pages = _pages_of((folder / "text.txt").read_text(encoding="utf-8"))
    ocr_doc = dataclasses.replace(doc, pages=pages, layer=pdfdoc.text_layer(pages), ocr=True)
    item.source_pages = doc.page_count
    if not any(p.strip() for p in pages):
        _mark(item, HELD, "OCR read no text from any page")
        return item, claim or ""
    front = frontmatter.read_front_matter(ocr_doc)
    _, rows = manifest.read_manifest(path.parent)
    row = rows.get(path.name)
    item.topic = row.topic if row else None
    plan = _Plan(
        DepositResult(path.parent, {path.name: item}), {path.name: ocr_doc}, {path.name: front},
        None, rows, {path.name: folder},
    )  # fmt: skip
    ident = identity.check_identity(ocr_doc, front)
    item.identity = ident
    item.gates["refusal"] = "clean"
    item.gates["identity"] = ident.verdict
    before = dedup.shelved_before(records.rows(env.data_root, "ingest_item"), doc.sha256)
    if before is not None:
        _mark(
            item,
            "DUPLICATE-EXACT",
            f"these bytes were ingested before: {before['shelved_path']}",
            cls="J",
        )
        item.dedup, item.duplicate_of = dedup.EXACT, str(before["shelved_path"])
        return item, claim or ""
    hit = holdings.held_match(env.holdings, front)
    if hit is not None:
        _mark(
            item, "DUPLICATE-HELD", f"the library holds this work: {hit.key} {hit.title!r}", cls="J"
        )
        item.dedup, item.duplicate_of = "HELD", hit.key
        item.gates["dedup"] = f"held as {hit.key}"
        return item, claim or ""
    item.gates["dedup"] = "clean (text read by OCR)"
    if ident.verdict == identity.MISMATCH:
        _mark(item, "HELD-IDENTITY", *ident.reasons)
        return item, claim or ""
    if not _shelve_plan(item, ocr_doc, front, env.sources_tree):
        return item, claim or ""
    if ident.verdict != identity.VERIFIED:
        item.unsure.append(f"identity {ident.verdict}: {ident.reasons[0]}")
    item.unsure.extend(ocr_flags(meta))
    item.notes.append(f"text read by OCR ({meta.get('file_status')}, {meta.get('lang')})")
    collections = env.gate.connector("ref").list_collections()
    _ingest_one(item, plan, env, collections)
    return item, claim or ""


def hand_back(env: IngestEnv, extracts_root: Path) -> list[ItemResult]:
    """Take up every file the OCR queue has finished and not yet handed back."""
    pending = [e for e in queue.read_queue(env.data_root, queue.OCR) if ready_for_handback(e)]
    if not pending:
        return []
    if env.holdings is None:
        env.holdings = holdings.load_holdings(env)
    out: list[ItemResult] = []
    for entry in pending:
        item, claim_id = _handle(entry, extracts_root, env)
        row = _item_row(item, Path(str(entry.get("path", ""))).parent.name, claim_id or None)
        row["ocr_status"] = entry.get("status")
        records.append(env.data_root, row, clock=env.clock, run_id=env.run_id)
        if hand_back_done(env):
            queue.update_entry(
                env.data_root, queue.OCR, item.sha256,
                handed_back_at=env.clock.now().isoformat(), handed_back=item.disposition,
                record_key=item.record_key,
            )  # fmt: skip
        out.append(item)
    holdings.rebuild_holdings_index(env)  # whole, never patched; the writes are already recorded
    return out
