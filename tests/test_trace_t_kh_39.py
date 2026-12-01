"""T-KH-39 (KH-39): each artifact records the run that made it and its inputs; an artifact with
no run record is reported as an orphan; every recorded artifact traces."""

from __future__ import annotations

import hashlib
from pathlib import Path

from conftest import FIXTURES_ROOT
from helpers import make_profile, report

from knowledgeharness.clock import FixedClock
from knowledgeharness.fixtures import prepare_run
from knowledgeharness.runtime.artifacts import record_artifact, trace
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record
from knowledgeharness.scoring import Rate


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_the_fixture_draft_traces_to_its_run_and_inputs_and_an_unrecorded_artifact_is_an_orphan(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    run_dir = prepare_run(FIXTURES_ROOT, "note-01", tmp_path / "run1")  # inputs only
    inputs = sorted((run_dir / "input").iterdir())
    log = RunLog(profile, clock)
    run_id = log.start(
        trigger="manual", command=("check", "note-01"), inputs=[sha(p) for p in inputs]
    )
    draft = profile.path("artifacts", "note-01", "ledger.md")
    draft.parent.mkdir(parents=True)
    draft.write_text("claim ledger\n", encoding="utf-8")
    record_artifact(profile, draft, run_id=run_id, inputs=[sha(p) for p in inputs], clock=clock)

    clean = trace(profile)
    assert clean.orphans == []
    (traced,) = clean.artifacts
    assert traced.run_id == run_id and traced.run_state == "RUNNING"
    assert traced.inputs == [sha(p) for p in inputs]
    assert traced.path == "artifacts/note-01/ledger.md"
    report("T-KH-39 recorded artifacts reported as orphans", Rate(0, 1))

    stray = profile.path("artifacts", "note-01", "stray.md")
    stray.write_text("made by nothing\n", encoding="utf-8")
    found = trace(profile).orphans
    assert [(o.reason, o.path) for o in found] == [
        ("no artifact record", "artifacts/note-01/stray.md")
    ]
    report("T-KH-39 orphan artifact reported", Rate(1, 1))


def test_an_artifact_record_naming_a_run_that_does_not_exist_is_an_orphan(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    RunLog(profile, clock).start(trigger="manual", command=("x",))  # so runs.jsonl exists
    f = profile.path("artifacts", "a.md")
    f.parent.mkdir(parents=True)
    f.write_text("a", encoding="utf-8")
    record_artifact(profile, f, run_id="run-00000000000000000000000000", inputs=[], clock=clock)
    (orphan,) = trace(profile).orphans
    assert "run record" in orphan.reason and orphan.path == "artifacts/a.md"


def test_an_artifact_record_with_no_run_id_or_no_inputs_field_is_an_orphan(
    tmp_path: Path, clock: FixedClock
) -> None:
    profile = make_profile(tmp_path)
    run_id = RunLog(profile, clock).start(trigger="manual", command=("x",))
    for name in ("norun.md", "noinputs.md"):
        f = profile.path("artifacts", name)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(name, encoding="utf-8")
    base = {"kind": "artifact", "sha256": "0" * 64, "component": "RUN", "harness_version": "x"}
    append_record(
        profile.path("artifacts.jsonl"),
        {**base, "path": "artifacts/norun.md", "inputs": []},
        clock=clock,
    )
    append_record(
        profile.path("artifacts.jsonl"),
        {**base, "path": "artifacts/noinputs.md", "run_id": run_id},
        clock=clock,
    )
    reasons = {o.path: o.reason for o in trace(profile).orphans}
    assert "no run_id" in reasons["artifacts/norun.md"]
    assert "inputs" in reasons["artifacts/noinputs.md"]


def test_an_artifact_with_an_empty_input_list_is_fine(tmp_path: Path, clock: FixedClock) -> None:
    profile = make_profile(tmp_path)
    run_id = RunLog(profile, clock).start(trigger="manual", command=("x",))
    f = profile.path("artifacts", "a.md")
    f.parent.mkdir(parents=True)
    f.write_text("a", encoding="utf-8")
    record_artifact(profile, f, run_id=run_id, inputs=[], clock=clock)
    assert trace(profile).orphans == []


def test_nothing_recorded_yet_is_an_empty_trace(tmp_path: Path) -> None:
    result = trace(make_profile(tmp_path))
    assert result.artifacts == [] and result.orphans == []
