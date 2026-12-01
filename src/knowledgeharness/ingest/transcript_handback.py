"""A finished transcription goes back to ingestion (increment I3, docs/spec/transcription.md
"Handing back to ingestion").

When the transcription queue has read a recording (`transcribed`) or given up on it
(`not_transcribed`), ingestion picks it up: a recording that could not be transcribed is held
with its cause; one that was is checked against its sidecar, shelved under its own name with the
sidecar beside it in `_extracts`, catalogued as an `audioRecording` or `videoRecording`, and
read back, all through the Write Gate as a PDF is. A recording has no front matter, so its
identity is UNVERIFIABLE and its title is its file name. Nothing waits for an answer (D34).
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from knowledgeharness.gate import GateRefused
from knowledgeharness.ingest import (
    catalogue,
    dedup,
    holdings,
    identity,
    manifest,
    names,
    pdfdoc,
    queue,
    records,
)
from knowledgeharness.ingest.front import FrontMatter
from knowledgeharness.ingest.handback import _last_claim
from knowledgeharness.ingest.pdfdoc import Document
from knowledgeharness.ingest.pipeline import (
    NOT_SENT,
    IngestEnv,
    ItemResult,
    _gate,
    _item_row,
    _mark,
    _receipt,
)
from knowledgeharness.ingest.transcribe import check

READY = ("transcribed", "not_transcribed")
HELD = "HELD-TRANSCRIPTION"
NOT_CHECKED = "machine transcript: not checked against the recording"


def ready_for_handback(entry: dict[str, Any]) -> bool:
    """The transcription run finished this file and ingestion has not taken it up yet."""
    return entry.get("status") in READY and not entry.get("handed_back_at")


def sidecar_problem(folder: Path, doc: Document) -> str | None:
    """Why the transcript sidecar cannot be trusted for this file, or None."""
    try:
        meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
        text = (folder / "text.txt").read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return f"the transcript sidecar cannot be read: {exc}"
    if meta.get("source_sha256") != doc.sha256:
        return "the transcript sidecar was made from other bytes than the file in the deposit"
    if meta.get("transcript") is not True:
        return "the sidecar is not a transcript sidecar"
    try:
        segments = check.read_sidecar(text)
    except ValueError as exc:
        return f"the sidecar is not time-coded: {exc}"
    if not segments:
        return "the transcript has no segments"
    return check.timecode_problem(segments, float(meta.get("seconds") or 0.0))


def hand_back_done(item: ItemResult, env: IngestEnv) -> bool:
    """A recording whose writes were sent, or that is held for a cause of its own, is done; one
    whose writes were only planned stays in the queue for a run that has a write key."""
    return env.send or item.disposition != NOT_SENT


def _running_time(seconds: float) -> str:
    total = round(seconds)
    return f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}"


def _title(path: Path) -> str:
    return " ".join(path.stem.replace("_", " ").split())


def recording_item(doc: Document, meta: dict[str, Any], *, ingested_on: str) -> dict[str, Any]:
    """The item as Zotero names its fields."""
    model = (meta.get("model") or {}).get("name", "a local model")
    extra = (
        f"Ingested {ingested_on}; identity UNVERIFIABLE (a recording has no front matter); "
        f"sha256 {doc.sha256}; text transcribed locally by {model} "
        f"({meta.get('segments')} segments, {meta.get('words')} words); {NOT_CHECKED}"
    )
    return {
        "itemType": "videoRecording" if doc.kind == "video" else "audioRecording",
        "title": _title(doc.path), "creators": [], "extra": extra,
        "runningTime": _running_time(float(meta.get("seconds") or 0.0)),
    }  # fmt: skip


def _stage(doc: Document, folder: Path, stage: Path, stem: str) -> list[Path]:
    dest = stage / stem
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("text.txt", "text.meta.json"):
        shutil.copyfile(folder / name, dest / name)
    lines = (folder / "text.txt").read_text(encoding="utf-8")
    md = f"# {stem}\n\nSource: {doc.name} (sha256 {doc.sha256}); machine transcript\n\n{lines}"
    (dest / f"{stem}.md").write_text(md, encoding="utf-8", newline="\n")
    return [dest / "text.txt", dest / "text.meta.json", dest / f"{stem}.md"]


def _handle(entry: dict[str, Any], extracts_root: Path, env: IngestEnv) -> tuple[ItemResult, str]:
    path = Path(str(entry.get("path", "")))
    doc = pdfdoc.load_document(path)
    item = ItemResult(path.name, str(entry["sha256"]), doc.kind, from_transcription=True)
    claim = _last_claim(env, item.sha256) or ""
    item.gates["refusal"] = "clean"
    if entry.get("status") == "not_transcribed":
        _mark(item, HELD, f"not transcribed: {entry.get('cause') or 'no cause was recorded'}")
        return item, claim
    if doc.sha256 != item.sha256:
        _mark(
            item, HELD, "the file in the deposit is not the file that was read (its bytes changed)"
        )
        return item, claim
    folder = Path(extracts_root) / path.stem
    problem = sidecar_problem(folder, doc)
    if problem:
        _mark(item, HELD, problem)
        return item, claim
    meta = json.loads((folder / "text.meta.json").read_text(encoding="utf-8"))
    if folder.resolve() == (env.sources_tree / "_extracts" / path.stem).resolve():
        _mark(
            item, HELD,
            "the working sidecar folder is the shelf's own _extracts folder, so the sidecar "
            "cannot be shelved there; transcribe into a working folder (the data root's extracts)",
        )  # fmt: skip
        return item, claim
    _, rows = manifest.read_manifest(path.parent)
    row = rows.get(path.name)
    item.topic = row.topic if row else None
    front = FrontMatter(_title(path), (), None, None, None, "none")
    ident = identity.Identity(
        identity.UNVERIFIABLE, ("a recording has no front matter to check its name against",),
        None, front,
    )  # fmt: skip
    item.identity = ident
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
        return item, claim
    item.gates["dedup"] = "clean (exact bytes only)"
    item.shelf = catalogue.shelf_for(item.topic)
    problem = names.path_problem(env.sources_tree / item.shelf, doc.name) or names.path_problem(
        env.sources_tree / "_extracts" / path.stem, f"{path.stem}.md"
    )
    if problem:
        _mark(item, "HELD-NAME", problem)
        item.gates["name"] = "held"
        return item, claim
    item.gates["name"] = "ok"
    item.shelved_path = env.sources_tree / item.shelf / doc.name
    item.unsure.append(f"identity {ident.verdict}: {ident.reasons[0]}")
    if meta.get("file_status") == "transcribed_suspect":
        why = [*meta.get("warnings", []), *(d.get("why", "") for d in meta.get("dropped", []))]
        item.unsure.append(
            f"transcript_suspect: {'; '.join(w for w in why if w) or 'see the meta'}"
        )
    item.notes.append(NOT_CHECKED)
    name = (meta.get("model") or {}).get("name")
    item.notes.append(f"text transcribed locally ({name}, {meta.get('language')})")
    _shelve_and_catalogue(item, doc, folder, meta, env)
    return item, claim


def plan_not_sent(
    item: ItemResult, doc: Document, meta: dict[str, Any], env: IngestEnv,
    collections: list[dict[str, Any]],
) -> None:  # fmt: skip
    """Every gate passed and there is no write key: list the writes that would be made, record
    them as not sent, and write nothing (no shelving, no sidecar, no catalogue record). The file
    stays where it is; a run with a write key takes it up."""
    assert item.shelved_path is not None
    rel = item.shelved_path.relative_to(env.sources_tree).as_posix()
    entry = recording_item(doc, meta, ingested_on=env.clock.now().date().isoformat())
    item.planned.append(f"files.shelve {doc.name} -> {rel}")
    item.planned.append(f"files.shelve sidecar -> _extracts/{item.shelved_path.stem}/")
    item.planned.append(f"ref.create_item {entry['itemType']} {entry['title']!r}")
    item.planned.append(f"ref.attach_linked_file {rel}")
    if catalogue.collection_key(item.topic, collections):
        item.planned.append(f"ref.add_to_collection {item.topic}")
    item.gates["write"] = "not sent: no write key"
    item.shelved_path = None
    _mark(item, NOT_SENT, "no write key in the profile: the writes were planned, none was sent")


def _shelve_and_catalogue(
    item: ItemResult, doc: Document, folder: Path, meta: dict[str, Any], env: IngestEnv
) -> None:
    assert item.shelved_path is not None
    if not env.send:
        plan_not_sent(item, doc, meta, env, env.gate.connector("ref").list_collections())
        return
    rel = item.shelved_path.relative_to(env.sources_tree).as_posix()
    try:
        _gate(env, "files.shelve", {"src": str(doc.path), "dest": rel})
    except GateRefused as exc:
        _mark(item, "HELD-WRITE", f"the gate refused the shelving: {exc.rule}")
        item.shelved_path = None
        return
    stem = item.shelved_path.stem
    try:
        stage = env.data_root / "staging" / env.run_id
        for staged in _stage(doc, folder, stage, stem):
            _gate(
                env, "files.shelve", {"src": str(staged), "dest": f"_extracts/{stem}/{staged.name}"}
            )
        item.gates["extraction"] = f"{meta.get('segments')} segments"
        entry = recording_item(doc, meta, ingested_on=env.clock.now().date().isoformat())
        created = _gate(env, "ref.create_item", {"item": entry})
        key = created.provider_ref
        if not key:
            raise RuntimeError("the reference manager returned no item key")
        item.record_key = key
        _gate(env, "ref.attach_linked_file", {"key": key, "path": str(item.shelved_path)})
        collections = env.gate.connector("ref").list_collections()
        wanted = catalogue.collection_key(item.topic, collections)
        if wanted:
            _gate(env, "ref.add_to_collection", {"key": key, "collection": wanted})
            item.notes.append(f"collection {item.topic}")
        else:
            item.notes.append(
                f"no collection matches {item.topic!r}: not filed in a collection (none is created)"
            )
        item.disposition = "INGESTED"
        _receipt(item, doc, entry, wanted, env)
    except Exception as exc:  # recorded and reported, never swallowed
        if item.disposition != "INGESTED":
            item.disposition = "SHELVED-UNCATALOGUED"
        item.reasons = (f"{type(exc).__name__}: {exc}",)
        item.unsure.append(f"stopped after shelving: {exc}")


def hand_back_transcripts(env: IngestEnv, extracts_root: Path) -> list[ItemResult]:
    """Take up every recording the transcription queue has finished and not yet handed back."""
    pending = [
        e for e in queue.read_queue(env.data_root, queue.TRANSCRIPTION) if ready_for_handback(e)
    ]
    if not pending:
        return []
    out: list[ItemResult] = []
    for entry in pending:
        item, claim_id = _handle(entry, extracts_root, env)
        row = _item_row(item, Path(str(entry.get("path", ""))).parent.name, claim_id or None)
        row["transcription_status"] = entry.get("status")
        records.append(env.data_root, row, clock=env.clock, run_id=env.run_id)
        if hand_back_done(item, env):
            queue.update_entry(
                env.data_root, queue.TRANSCRIPTION, item.sha256,
                handed_back_at=env.clock.now().isoformat(), handed_back=item.disposition,
                record_key=item.record_key,
            )  # fmt: skip
        out.append(item)
    if env.holdings is None:
        env.holdings = holdings.load_holdings(env)
    holdings.rebuild_holdings_index(env)  # whole, never patched; the writes are already recorded
    return out
