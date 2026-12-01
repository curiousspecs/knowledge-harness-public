"""Ingestion of one deposit: claim it, class every file by its content, refuse what is not a
work, find duplicates, read identity from the file, shelve, catalogue through the Write Gate,
read each write back and record a receipt (docs/21 3.16, KH-62; D34).

Nothing waits for approval (D34): a file that passes its gates is shelved and catalogued in the
same pass, and the ingestion report says afterwards what was done. Every write outside the data
root (a shelved file, a derived file, a reference-manager record) is an operation the gate
planned, tokened, made and read back; this module holds no handle on the reference manager but
the gate's. The harness deletes nothing: a duplicate, a refusal or a held file stays in the
deposit and is named in the report.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.gate import Caller, GateRefused, WriteGate
from knowledgeharness.ids import new_id
from knowledgeharness.ingest import (
    catalogue,
    dedup,
    holdings,
    identity,
    manifest,
    names,
    pdfdoc,
    queue,
    receipts,
    records,
    refusal,
)
from knowledgeharness.ingest import front as frontmatter
from knowledgeharness.ingest.extract import Extraction, extract_pdf
from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.ingest.identity import Identity
from knowledgeharness.ingest.manifest import Work
from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.refsource import HoldingsIndex

INGEST = "INGEST"  # in a plan: this file would be ingested
NOT_SENT = "PLANNED-NOT-SENT"  # every gate passed; the writes were planned and not sent


@dataclass
class IngestEnv:
    data_root: Path
    sources_tree: Path
    gate: WriteGate
    clock: Clock
    run_id: str
    approval: str
    caller: Caller = field(default_factory=Caller)
    holdings: HoldingsIndex | None = None
    randbytes: Callable[[int], bytes] = os.urandom
    send: bool = True  # False: run every gate, plan the writes, send none (no write key)


@dataclass
class ItemResult:
    name: str
    sha256: str
    kind: str
    cls: str = "A"
    disposition: str = INGEST
    identity: Identity | None = None
    reasons: tuple[str, ...] = ()
    dedup: str = "clean"
    duplicate_of: str | None = None
    keeper: str | None = None
    jaccard: float | None = None
    record_key: str | None = None
    shelf: str | None = None
    shelved_path: Path | None = None
    topic: str | None = None
    receipt: receipts.Receipt | None = None
    notes: list[str] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)
    wanted: Work | None = None
    wanted_url: str | None = None
    gates: dict[str, str] = field(default_factory=dict)
    pages: int | None = None  # pages written to the sidecar
    source_pages: int | None = None  # pages the file has
    from_ocr: bool = False  # handed back from the OCR queue (increment I2)
    from_transcription: bool = False  # handed back from the transcription queue (I3)
    planned: list[str] = field(default_factory=list)  # writes planned and not sent


@dataclass
class DepositResult:
    deposit: Path
    items: dict[str, ItemResult]
    claim_id: str | None = None
    manifest_kept: Path | None = None
    holdings_index: Path | None = None
    problems: list[str] = field(default_factory=list)

    @property
    def shelved(self) -> list[ItemResult]:
        return [i for i in self.items.values() if i.disposition == "INGESTED"]


# -- planning: classify every file, write nothing ------------------------------------------


@dataclass
class _Plan:
    result: DepositResult
    docs: dict[str, Document]
    fronts: dict[str, FrontMatter]
    manifest_path: Path | None
    rows: dict[str, manifest.Row]
    ocr: dict[str, Path] = field(default_factory=dict)  # file name -> folder of its OCR sidecar


def _entries(deposit: Path) -> list[Path]:
    out = []
    for path in sorted(Path(deposit).iterdir()):
        if not path.is_file() or manifest.TEMPORARY.search(path.name):
            continue
        if manifest.MANIFEST_NAME.match(path.name):
            continue
        out.append(path)
    return out


def _mark(item: ItemResult, disposition: str, *reasons: str, cls: str | None = None) -> None:
    item.disposition = disposition
    item.reasons = tuple(reasons)
    if cls:
        item.cls = cls


def _classify_files(plan: _Plan) -> list[str]:
    """Refusals, recordings and image-only PDFs leave here; the rest are candidates."""
    candidates: list[str] = []
    recordings: dict[str, str] = {}  # sha256 -> the first recording with these bytes
    for name, doc in plan.docs.items():
        item = plan.result.items[name]
        item.source_pages = doc.page_count or None
        why = refusal.refusal_reason(doc)
        if why:
            _mark(item, "REFUSED", why, cls="J")
            item.gates["refusal"] = "refused"
            row = plan.rows.get(name)
            work = manifest.work_named(row) if row else None
            if work:
                item.wanted, item.cls = work, "C"
                item.wanted_url = refusal.source_url(doc)
            continue
        item.gates["refusal"] = "clean"
        if doc.kind in ("audio", "video"):
            item.gates["dedup"] = "exact bytes only"
            if doc.sha256 in recordings:
                first = recordings[doc.sha256]
                _mark(item, "DUPLICATE-EXACT", f"the same bytes as {first}", cls="J")
                item.dedup, item.duplicate_of = dedup.EXACT, first
                item.gates["dedup"] = f"exact of {first}"
                continue
            recordings[doc.sha256] = name
            _mark(item, "QUEUED-TRANSCRIPTION", f"a {doc.kind} recording: queued for transcription")
            continue
        candidates.append(name)
    return candidates


def _group_duplicates(plan: _Plan, candidates: list[str]) -> list[str]:
    """Exact bytes, then author-gated text similarity; the better copy of a pair is kept."""
    keepers: list[str] = []
    items, docs, fronts = plan.result.items, plan.docs, plan.fronts
    for name in candidates:
        for kname in keepers:
            verdict = dedup.classify_pair(docs[name], fronts[name], docs[kname], fronts[kname])
            if verdict.kind not in (dedup.EXACT, dedup.DUPLICATE):
                continue
            winner, loser, why = dedup.keeper_of(docs[name], docs[kname])
            disposition = "DUPLICATE-EXACT" if verdict.kind == dedup.EXACT else "DUPLICATE-NEAR"
            lost = items[loser.name]
            _mark(lost, disposition, *why, cls="J")
            lost.dedup, lost.duplicate_of, lost.keeper = verdict.kind, winner.name, winner.name
            lost.jaccard = verdict.jaccard
            lost.gates["dedup"] = f"{verdict.kind.lower()} of {winner.name}"
            for other in items.values():  # whatever pointed at the loser now points at the winner
                if other.duplicate_of == loser.name:
                    other.duplicate_of = other.keeper = winner.name
            if winner.name == name:
                keepers[keepers.index(kname)] = name
            break
        else:
            keepers.append(name)
    return keepers


def _library_checks(
    plan: _Plan, keepers: list[str], env: IngestEnv | None, data_root: Path | None
) -> None:
    earlier = records.rows(data_root, "ingest_item") if data_root else []
    index = env.holdings if env else None
    for item in plan.result.items.values():  # a recording ingested before is not queued again
        before = dedup.shelved_before(earlier, item.sha256)
        if item.disposition == "QUEUED-TRANSCRIPTION" and before is not None:
            _mark(
                item, "DUPLICATE-EXACT",
                f"these bytes were ingested before: {before['shelved_path']}", cls="J",
            )  # fmt: skip
            item.dedup, item.duplicate_of = dedup.EXACT, str(before["shelved_path"])
            item.gates["dedup"] = "exact, already in the library"
    for name in keepers:
        item, doc, front = plan.result.items[name], plan.docs[name], plan.fronts[name]
        before = dedup.shelved_before(earlier, doc.sha256)
        if before is not None:
            _mark(
                item,
                "DUPLICATE-EXACT",
                f"these bytes were ingested before: {before['shelved_path']}",
                cls="J",
            )
            item.dedup, item.duplicate_of = dedup.EXACT, str(before["shelved_path"])
            item.gates["dedup"] = "exact, already in the library"
            continue
        if pdfdoc.image_only(doc):
            item.dedup = dedup.POSSIBLE
            item.gates["dedup"] = "possible (image-only: no text to compare)"
            continue
        hit = holdings.held_match(index, front)
        if hit is not None:
            _mark(
                item,
                "DUPLICATE-HELD",
                f"the library holds this work: {hit.key} {hit.title!r}",
                cls="J",
            )
            item.dedup, item.duplicate_of = "HELD", hit.key
            item.gates["dedup"] = f"held as {hit.key}"
            continue
        item.gates["dedup"] = "clean"


def _decide(plan: _Plan, keepers: list[str], tree: Path) -> None:
    """Identity, the title, the shelf path: the last gates before a write."""
    for name in keepers:
        item, doc, front = plan.result.items[name], plan.docs[name], plan.fronts[name]
        if item.disposition != INGEST:
            continue
        row = plan.rows.get(name)
        item.topic = row.topic if row else None
        if pdfdoc.image_only(doc):
            ident = identity.check_identity(doc, front)
            item.identity = ident
            item.gates["identity"] = ident.verdict
            _mark(item, "QUEUED-OCR", "image-only: no text layer; OCR is increment I2")
            continue
        ident = identity.check_identity(doc, front)
        item.identity = ident
        item.gates["identity"] = ident.verdict
        if ident.verdict == identity.MISMATCH:
            _mark(item, "HELD-IDENTITY", *ident.reasons)
            continue
        if _shelve_plan(item, doc, front, tree):
            if ident.verdict != identity.VERIFIED:
                item.unsure.append(f"identity {ident.verdict}: {ident.reasons[0]}")
            if doc.layer is not None and doc.layer.band != "FULL":
                item.unsure.append(f"text layer {doc.layer.band}")


def _shelve_plan(item: ItemResult, doc: Document, front: FrontMatter, tree: Path) -> bool:
    """The title, the shelf and the shelved name; False (with the item held) when one is missing
    or too long."""
    if not front.title:
        _mark(item, "HELD-NO-TITLE", "no title could be read from the file itself")
        return False
    item.shelf = catalogue.shelf_for(item.topic)
    new_name = names.normalise_name(
        front.authors, front.year, front.title, front.doi, doc.path.suffix
    )
    stem = Path(new_name).stem
    problem = names.path_problem(tree / item.shelf, new_name) or names.path_problem(
        tree / "_extracts" / stem, f"{stem}.md"
    )
    if problem:
        _mark(item, "HELD-NAME", problem)
        item.gates["name"] = "held"
        return False
    item.gates["name"] = "ok"
    item.shelved_path = tree / item.shelf / new_name
    if new_name != doc.name:
        item.notes.append(f"renamed on shelving: {doc.name!r} -> {new_name!r}")
    return True


def plan_deposit(
    deposit: Path, *, data_root: Path | None = None, env: IngestEnv | None = None,
    tree: Path | None = None,
) -> _Plan:  # fmt: skip
    """Classify every file in the deposit. Reads only; writes nothing anywhere."""
    deposit = Path(deposit)
    manifest_path, rows = manifest.read_manifest(deposit)
    docs: dict[str, Document] = {}
    for path in _entries(deposit):
        docs[path.name] = pdfdoc.load_document(path)
    fronts = {n: frontmatter.read_front_matter(d) for n, d in docs.items()}
    items = {n: ItemResult(n, d.sha256, d.kind) for n, d in docs.items()}
    plan = _Plan(DepositResult(deposit, items), docs, fronts, manifest_path, rows)
    candidates = _classify_files(plan)
    keepers = _group_duplicates(plan, candidates)
    root = env.data_root if env else data_root
    _library_checks(plan, keepers, env, root)
    sources = env.sources_tree if env else (tree or Path("."))
    _decide(plan, keepers, sources)
    return plan


# -- executing: claim, then write through the gate -----------------------------------------


def _gate(env: IngestEnv, op: str, args: dict[str, Any]) -> Any:
    return env.gate.execute(op, args, approval=env.approval, caller=env.caller, gates_passed=True)


def _write_claim(plan: _Plan, env: IngestEnv) -> str:
    claim_id = new_id("item", env.clock, env.randbytes)
    man = plan.manifest_path
    listed = [
        {
            "file": name, "sha256": item.sha256, "size": plan.docs[name].size,
            "kind": item.kind, "class": item.cls,
        }
        for name, item in plan.result.items.items()
    ]  # fmt: skip
    kept = (
        {"file": man.name, "sha256": pdfdoc.load_document(man).sha256, "class": "K"}
        if man
        else None
    )
    records.append(
        env.data_root,
        {
            "kind": "ingest_claim", "claim_id": claim_id, "claimant": env.caller.actor,
            "deposit": plan.result.deposit.name, "claimed_at": env.clock.now().isoformat(),
            "manifest": kept, "files": listed,
        },
        clock=env.clock, run_id=env.run_id,
    )  # fmt: skip
    return claim_id


def _keep_manifest(plan: _Plan, env: IngestEnv) -> Path | None:
    """The manifest is the deposit's record: kept in the sources tree, once, by its bytes."""
    if plan.manifest_path is None or not env.send:
        return None
    sha = pdfdoc.load_document(plan.manifest_path).sha256
    rel = f"_manifests/{env.clock.now().date().isoformat()}-{sha[:8]}/{plan.manifest_path.name}"
    dest = env.sources_tree / rel
    if dest.exists():
        return dest
    try:
        _gate(env, "files.shelve", {"src": str(plan.manifest_path), "dest": rel})
    except GateRefused:
        return None
    return dest


def _stage_ocr_sidecar(doc: Document, folder: Path, stage: Path, stem: str) -> Extraction:
    """The OCR sidecar, as the OCR run wrote it, plus the same `<stem>.md` view a text-layer file
    gets (no figures: the pages are scans)."""
    out = Extraction(pages=doc.page_count)
    dest = stage / stem
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("text.txt", "text.meta.json"):
        shutil.copyfile(folder / name, dest / name)
        out.files.append(dest / name)
    md = [f"# {stem}\n", f"Source: {doc.name} (sha256 {doc.sha256}); text read by OCR\n"]
    md += [f"## Page {n}\n\n{text}\n" for n, text in enumerate(doc.pages, 1)]
    (dest / f"{stem}.md").write_text("\n".join(md), encoding="utf-8", newline="\n")
    out.files.append(dest / f"{stem}.md")
    return out


def _stage_and_shelve_extracts(
    item: ItemResult, doc: Document, env: IngestEnv, ocr_folder: Path | None = None
) -> None:
    assert item.shelved_path is not None
    stem = item.shelved_path.stem
    stage = env.data_root / "staging" / env.run_id
    if ocr_folder is not None:
        out = _stage_ocr_sidecar(doc, ocr_folder, stage, stem)
    else:
        out = extract_pdf(doc, stage, stem)
    if out.problem:
        item.gates["extraction"] = f"failed: {out.problem}"
        item.unsure.append(f"extraction: {out.problem}")
        return
    for path in out.files:
        _gate(env, "files.shelve", {"src": str(path), "dest": f"_extracts/{stem}/{path.name}"})
    item.pages = out.pages
    item.gates["extraction"] = f"{out.pages} pages"
    if out.figures:
        item.notes.append(f"{out.figures} figure(s) extracted")
    item.notes.extend(out.skipped)


def plan_not_sent(
    item: ItemResult, doc: Document, front: FrontMatter, env: IngestEnv,
    collections: list[dict[str, Any]],
) -> None:  # fmt: skip
    """Every gate passed and there is no write key: list the writes that would be made, record
    them as not sent, and write nothing (no shelving, no catalogue record). The file stays where it
    is; a run with a write key takes it up."""
    assert item.shelved_path is not None
    rel = item.shelved_path.relative_to(env.sources_tree).as_posix()
    entry = catalogue.zotero_item(
        doc, front, verdict=item.identity.verdict if item.identity else "UNVERIFIABLE",
        ingested_on=env.clock.now().date().isoformat(),
    )  # fmt: skip
    item.planned.append(f"files.shelve {doc.name} -> {rel}")
    if doc.kind == "pdf":
        item.planned.append(f"files.shelve sidecar -> _extracts/{item.shelved_path.stem}/")
    item.planned.append(f"ref.create_item {entry['itemType']} {entry['title']!r}")
    item.planned.append(f"ref.attach_linked_file {rel}")
    wanted = catalogue.collection_key(item.topic, collections)
    if wanted:
        item.planned.append(f"ref.add_to_collection {item.topic}")
    item.gates["write"] = "not sent: no write key"
    item.shelved_path = None
    _mark(item, NOT_SENT, "no write key in the profile: the writes were planned, none was sent")


def _ingest_one(
    item: ItemResult, plan: _Plan, env: IngestEnv, collections: list[dict[str, Any]]
) -> None:
    doc, front = plan.docs[item.name], plan.fronts[item.name]
    assert item.shelved_path is not None and item.identity is not None
    if not env.send:
        plan_not_sent(item, doc, front, env, collections)
        return
    rel = item.shelved_path.relative_to(env.sources_tree).as_posix()
    try:
        _gate(env, "files.shelve", {"src": str(doc.path), "dest": rel})
    except GateRefused as exc:
        _mark(item, "HELD-WRITE", f"the gate refused the shelving: {exc.rule}")
        item.shelved_path = None
        return
    try:
        if doc.kind == "pdf":
            _stage_and_shelve_extracts(item, doc, env, plan.ocr.get(item.name))
        else:
            item.gates["extraction"] = "none (no page structure)"
            item.notes.append("no page-delimited sidecar: this is not a paged file")
        entry = catalogue.zotero_item(
            doc,
            front,
            verdict=item.identity.verdict,
            ingested_on=env.clock.now().date().isoformat(),
        )
        created = _gate(env, "ref.create_item", {"item": entry})
        key = created.provider_ref
        if not key:
            raise RuntimeError("the reference manager returned no item key")
        item.record_key = key
        _gate(env, "ref.attach_linked_file", {"key": key, "path": str(item.shelved_path)})
        wanted = catalogue.collection_key(item.topic, collections)
        if wanted:
            _gate(env, "ref.add_to_collection", {"key": key, "collection": wanted})
            item.notes.append(f"collection {item.topic}")
        else:
            item.notes.append(
                f"no collection matches {item.topic!r}: not filed in a collection (none is created)"
            )
        if entry["itemType"] != "journalArticle" and doc.kind == "pdf":
            item.notes.append("no venue read from the file: catalogued as a report")
            item.unsure.append("no venue read")
        item.disposition = "INGESTED"
        _receipt(item, doc, entry, wanted, env)
    except Exception as exc:  # recorded and reported, never swallowed
        if item.disposition != "INGESTED":
            item.disposition = "SHELVED-UNCATALOGUED"
        item.reasons = (f"{type(exc).__name__}: {exc}",)
        item.unsure.append(f"stopped after shelving: {exc}")


def _receipt(
    item: ItemResult, doc: Document, entry: dict[str, Any], collection: str | None, env: IngestEnv
) -> None:
    assert item.shelved_path is not None and item.record_key is not None
    seen = env.gate.connector("ref").get_item(key=item.record_key)
    expected = receipts.Expected(
        item.record_key, str(entry["title"]), str(entry["itemType"]), collection,
        item.shelved_path, doc.sha256,
    )  # fmt: skip
    arms = receipts.arm_problems(expected, seen)
    rcpt = receipts.Receipt(new_id("rcpt", env.clock, env.randbytes), item.record_key, arms,
                            (seen or {}).get("title"), receipts.failures(arms))  # fmt: skip
    item.receipt = rcpt
    item.gates["receipt"] = "ok" if not rcpt.problems else "FAILED"
    item.unsure.extend(rcpt.problems)
    records.append(
        env.data_root,
        {
            "kind": "ingest_receipt", "rcpt_id": rcpt.rcpt_id, "file": item.name,
            "record_key": item.record_key, "sha256": doc.sha256, "title": rcpt.title,
            "shelved_path": str(item.shelved_path), "arms": arms,
        },
        clock=env.clock, run_id=env.run_id,
    )  # fmt: skip


def _queue(item: ItemResult, plan: _Plan, env: IngestEnv) -> None:
    doc = plan.docs[item.name]
    if item.disposition == "QUEUED-OCR":
        added = queue.add_entry(
            env.data_root, queue.OCR,
            {
                "file": item.name, "sha256": doc.sha256, "pages": doc.page_count,
                "path": str(doc.path),
            },
            clock=env.clock,
        )  # fmt: skip
    else:
        added = queue.add_entry(
            env.data_root, queue.TRANSCRIPTION,
            {"file": item.name, "sha256": doc.sha256, "path": str(doc.path)}, clock=env.clock,
        )  # fmt: skip
    if not added:
        item.notes.append("already in the queue")


def _item_row(item: ItemResult, deposit: str, claim_id: str | None) -> dict[str, Any]:
    w = item.wanted
    return {
        "kind": "ingest_item", "file": item.name, "sha256": item.sha256, "class": item.cls,
        "deposit": deposit, "disposition": item.disposition,
        "identity": item.identity.verdict if item.identity else None,
        "identity_reasons": list(item.identity.reasons) if item.identity else [],
        "reasons": list(item.reasons), "dedup": item.dedup,
        "duplicate_of": item.duplicate_of, "keeper": item.keeper, "jaccard": item.jaccard,
        "record_key": item.record_key, "shelf": item.shelf,
        "shelved_path": str(item.shelved_path) if item.shelved_path else None,
        "topic": item.topic, "notes": item.notes, "unsure": item.unsure, "gates": item.gates,
        "pages": item.pages, "source_pages": item.source_pages, "claim_id": claim_id,
        "from_ocr": item.from_ocr, "from_transcription": item.from_transcription,
        "planned": item.planned,
        "wanted": (
            {"authors": w.authors, "title": w.title, "citation": w.citation, "url": item.wanted_url}
            if w else None
        ),
    }  # fmt: skip


def _write_items(plan: _Plan, env: IngestEnv) -> None:
    for item in plan.result.items.values():
        row = _item_row(item, plan.result.deposit.name, plan.result.claim_id)
        records.append(env.data_root, row, clock=env.clock, run_id=env.run_id)


def ingest_deposit(deposit: Path, env: IngestEnv) -> DepositResult:
    """Ingest one deposit: plan it, claim it, then write what passed its gates."""
    if env.holdings is None:
        env.holdings = holdings.load_holdings(env)
    plan = plan_deposit(deposit, env=env)
    result = plan.result
    result.claim_id = _write_claim(plan, env)
    result.manifest_kept = _keep_manifest(plan, env)
    collections = env.gate.connector("ref").list_collections()
    for item in result.items.values():
        if item.disposition == INGEST:
            _ingest_one(item, plan, env, collections)
        elif item.disposition in ("QUEUED-OCR", "QUEUED-TRANSCRIPTION"):
            _queue(item, plan, env)
    _write_items(plan, env)
    try:  # rebuilt whole, never patched: the next run's library check reads it
        result.holdings_index = holdings.rebuild_holdings_index(env)
    except Exception as exc:  # the writes are done and recorded; say the index is stale
        result.problems.append(f"holdings index not rebuilt: {type(exc).__name__}: {exc}")
    return result
