"""Provenance (KH-39): every artifact records the run that made it and its inputs.

Artifacts live under `<data root>/artifacts/`. Each has an `artifact` record in `artifacts.jsonl`:
its path, the SHA-256 of its bytes when recorded, the `run_id` that made it and the hashes of its
inputs (an empty list is a statement that it had none). `trace` follows each record to its run
and reports as orphans: a file under `artifacts/` with no record, a record with no `run_id`, a
record whose run is not in `runs.jsonl`, and a record with no `inputs` field.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from knowledgeharness.clock import Clock, SystemClock
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record, read_data, stamp

ARTIFACT_DIR = "artifacts"


@dataclass(frozen=True)
class TracedArtifact:
    path: str
    run_id: str
    run_state: str
    inputs: list[str]


@dataclass(frozen=True)
class Orphan:
    path: str
    reason: str


@dataclass(frozen=True)
class TraceReport:
    artifacts: list[TracedArtifact] = field(default_factory=list)
    orphans: list[Orphan] = field(default_factory=list)


def record_artifact(
    profile: InstallationProfile,
    path: Path,
    *,
    run_id: str,
    inputs: Sequence[str],
    clock: Clock,
) -> None:
    rel = Path(path).resolve().relative_to(profile.data_root.resolve()).as_posix()
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    append_record(
        profile.path("artifacts.jsonl"),
        stamp(
            "RUN",
            {
                "kind": "artifact",
                "path": rel,
                "sha256": digest,
                "run_id": run_id,
                "inputs": list(inputs),
            },
        ),
        clock=clock,
    )


def _orphans(profile: InstallationProfile, runs: set[str]) -> list[Orphan]:
    records = read_data(profile.path("artifacts.jsonl"), "artifact")
    out: list[Orphan] = []
    recorded: set[str] = set()
    for rec in records:
        path = str(rec["path"])
        recorded.add(path)
        run_id = rec.get("run_id")
        if not run_id:
            out.append(Orphan(path, "no run_id recorded"))
        elif run_id not in runs:
            out.append(Orphan(path, f"no run record for {run_id}"))
        elif not isinstance(rec.get("inputs"), list):
            out.append(Orphan(path, "inputs not recorded"))
    root = profile.path(ARTIFACT_DIR)
    if root.exists():
        for f in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = f.relative_to(profile.data_root).as_posix()
            if rel not in recorded:
                out.append(Orphan(rel, "no artifact record"))
    return out


def trace(profile: InstallationProfile) -> TraceReport:
    runs = RunLog(profile, SystemClock()).all()
    orphans = _orphans(profile, set(runs))
    bad = {o.path for o in orphans}
    traced = [
        TracedArtifact(
            str(r["path"]),
            str(r["run_id"]),
            str(runs[str(r["run_id"])]["state"]),
            list(r["inputs"]),
        )
        for r in read_data(profile.path("artifacts.jsonl"), "artifact")
        if str(r["path"]) not in bad
    ]
    return TraceReport(traced, orphans)
