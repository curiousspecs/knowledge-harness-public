"""The judge inside the claim pipeline: every judgement is a `shadow` row and no claim's status
changes (KH-04, D3 unanswered)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from cc_world import World
from cl_world import build_world
from gw_rig import make_rig
from helpers import make_profile

from knowledgeharness.claims import check_piece
from knowledgeharness.claims.calibrate import CalibrationRun
from knowledgeharness.claims.judge import JudgeConfig, SupportJudge
from knowledgeharness.clock import FixedClock
from knowledgeharness.refsource import FileSource, HoldingsIndex
from knowledgeharness.runtime.stores import read_data

NOW = datetime(2026, 11, 22, 12, 0, 0, tzinfo=UTC)
CFG = JudgeConfig(model="stub-nli", revision="r1", file_sha256="0" * 64)
DRAFT = (
    "[1] Members paid four shillings a year (Harrow 2001, 1). "
    "[2] The hall was lit by gas. [3] A projector was bought second hand for eleven pounds "
    "(Harrow 2001, 5).\n"
)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


def _run(tmp_path: Path, clock: FixedClock, judge: SupportJudge | None) -> Any:
    paths = build_world(tmp_path)
    profile = make_profile(tmp_path)
    return check_piece(
        root=profile.data_root,
        piece_id="p1",
        draft_text=DRAFT,
        source=FileSource(paths["bib"]),
        holdings=HoldingsIndex.load(paths["holdings"]),
        sidecar_root=paths["sidecars"],
        transport=World(),
        clock=clock,
        run_id="run-TEST",
        sleep=lambda _s: None,
        judge=judge,
    )


def _judge(tmp_path: Path, clock: FixedClock, reply: dict[str, object]) -> SupportJudge:
    rig = make_rig(tmp_path / "gw", clock, stub_route=True)
    rig.stub.reply = json.dumps(reply)
    cal = CalibrationRun.for_tests(config_hash=CFG.hash(), threshold=0.5, calibration_id="cal-9")
    return SupportJudge(rig.gateway, config=CFG, calibration=cal)


def test_judged_rows_are_shadow_and_no_status_changes(tmp_path: Path, clock: FixedClock) -> None:
    plain = _run(tmp_path / "a", clock, None)
    reply = {"verdict": "SUPPORTS", "sentence": "x"}
    judged = _run(tmp_path / "b", clock, _judge(tmp_path / "b", clock, reply))
    assert [(r["claim_text"], r["status"], r["cause"]) for r in plain.rows] == [
        (r["claim_text"], r["status"], r["cause"]) for r in judged.rows
    ]
    assert not any(r["status"] == "SUPPORTED" for r in judged.rows)
    sj = [
        r
        for r in read_data(tmp_path / "b" / "data" / "pieces" / "p1" / "ledger.jsonl")
        if r["kind"] == "support_judgement"
    ]
    assert sj and all(r["written_as"] == "shadow" for r in sj)
    assert all(r["config_hash"] == CFG.hash() and r["calibration_id"] == "cal-9" for r in sj)
    assert "shadow" in judged.header


def test_a_claim_with_no_located_passage_is_not_sent_to_the_judge(
    tmp_path: Path, clock: FixedClock
) -> None:
    judge = _judge(tmp_path, clock, {"verdict": "SUPPORTS", "sentence": "x"})
    res = _run(tmp_path, clock, judge)
    sj = {
        r["claim_text"]: r for r in read_data(res.ledger.path) if r["kind"] == "support_judgement"
    }
    uncited = (
        next(v for k, v in sj.items() if "lit by gas" in k)
        if any("lit by gas" in k for k in sj)
        else None
    )
    assert uncited is None  # an uncited claim has no support row at all: nothing to judge
