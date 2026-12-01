"""A public claim-support set for a calibration run, until the owner's own set exists (D13).

WiCE (Kamoi et al. 2023): a Wikipedia sentence, the sentences of the web pages it cites, and one
of three labels. The copy used is `tasksource/wice` on huggingface.co at a pinned revision,
licence CC BY-SA 4.0 as that repository states it; the evidence text itself comes from third
parties' web pages and is used here only to measure, never stored in this repository. Mapping
(mine, and an approximation): `supported` is SUPPORTS; `partially_supported`, where part of the
claim is not in the evidence, is DOES NOT with reason OVERSTATES, the nearest of the data model's
reasons; `not_supported` is DOES NOT with reason NOT IN PASSAGE. WiCE is Wikipedia and web text,
not the owner's field: its rates say nothing certain about humanities prose.
"""

from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path
from typing import Any

from knowledgeharness.claims.calibrate import Pair
from knowledgeharness.runtime.nli_backend import DEFAULT_MODEL, ModelInfo, file_sha256

WICE_REPO = "tasksource/wice"
WICE_REVISION = "49055086c199701ee46260f687f4fa4f836fb751"
WICE_LICENCE = (
    "CC BY-SA 4.0 (as stated by the tasksource/wice card; evidence is third-party web text)"
)
WICE_FILE = "test.jsonl"
_MAP = {
    "supported": ("SUPPORTS", None),
    "partially_supported": ("DOES NOT", "OVERSTATES"),
    "not_supported": ("DOES NOT", "NOT IN PASSAGE"),
}


def fetch_model(dest: Path, info: ModelInfo = DEFAULT_MODEL) -> Path:
    """Download the pinned revision into `dest`; the weight file's hash must match."""
    dest.mkdir(parents=True, exist_ok=True)
    for rel in (*info.extra_files, info.file):
        target = dest / rel
        if rel == info.file and target.exists() and file_sha256(target) == info.sha256:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{info.name}/resolve/{info.revision}/{rel}"
        with urllib.request.urlopen(url, timeout=600) as resp, open(target, "wb") as out:
            while block := resp.read(1 << 20):
                out.write(block)
    got = file_sha256(dest / info.file)
    if got != info.sha256:
        raise ValueError(f"{info.file}: hash {got} is not the pinned {info.sha256}")
    return dest


def fetch_wice(dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"wice_{WICE_FILE}"
    url = f"https://huggingface.co/datasets/{WICE_REPO}/resolve/{WICE_REVISION}/{WICE_FILE}"
    with urllib.request.urlopen(url, timeout=600) as resp:
        target.write_bytes(resp.read())
    return target


def file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_wice(path: Path, n: int, seed: str = "kh-inc8") -> list[Pair]:
    """`n` pairs drawn without replacement, each label in its natural proportion, the draw fixed
    by `seed`; `n` of 0 takes every pair."""
    rows: list[dict[str, Any]] = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    by_label: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        if r["label"] in _MAP:
            by_label.setdefault(r["label"], []).append(i)
    total = sum(len(v) for v in by_label.values())
    take = total if n <= 0 else min(n, total)
    chosen: list[int] = []
    for label in sorted(by_label):
        idx = sorted(by_label[label], key=lambda i: hashlib.sha256(f"{seed}/{i}".encode()).digest())
        chosen += idx[: round(take * len(idx) / total)]
    pairs = []
    for i in sorted(chosen):
        r = rows[i]
        label, reason = _MAP[r["label"]]
        evidence = r["evidence"]
        passage = "\n".join(evidence) if isinstance(evidence, list) else str(evidence)
        pairs.append(Pair(f"wice-test-{i}", str(r["claim"]), passage, label, reason))
    return pairs
