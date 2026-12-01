"""The OCR and transcription queues (`ocr_queue.json`, `transcription_queue.json` in the data
root). Ingestion queues (increment I1); OCR (increment I2, `ingest/ocr`) reads the OCR queue and
writes each entry's status back; transcription is increment I3. A file is queued once: the same
bytes already queued are not queued again."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock

OCR, TRANSCRIPTION = "ocr_queue.json", "transcription_queue.json"


def read_queue(data_root: Path, which: str) -> list[dict[str, Any]]:
    path = Path(data_root) / which
    if not path.exists():
        return []
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return list(loaded) if isinstance(loaded, list) else []


def add_entry(data_root: Path, which: str, entry: dict[str, Any], *, clock: Clock) -> bool:
    """Queue `entry`; False if these bytes are already in the queue."""
    items = read_queue(data_root, which)
    if any(e.get("sha256") == entry["sha256"] for e in items):
        return False
    items.append({**entry, "status": "queued", "queued_at": clock.now().isoformat()})
    path = Path(data_root) / which
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return True


def update_entry(data_root: Path, which: str, sha256: str, **fields: Any) -> bool:
    """Set `fields` on the queued entry with these bytes; False if there is none."""
    items = read_queue(data_root, which)
    hit = False
    for entry in items:
        if entry.get("sha256") == sha256:
            entry.update(fields)
            hit = True
    if not hit:
        return False
    path = Path(data_root) / which
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return True
