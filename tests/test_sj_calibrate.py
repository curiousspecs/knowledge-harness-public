"""The calibration run of data model section 7: a threshold fixed once on a development half,
every printed rate from the held-out half, each rate with its counts and interval."""

from __future__ import annotations

from pathlib import Path

import pytest
from gw_rig import make_rig

from knowledgeharness.claims.calibrate import (
    CalibrationStore,
    Pair,
    RawJudgement,
    calibrate,
    choose_threshold,
    split_halves,
)
from knowledgeharness.claims.judge import JudgeConfig
from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.gateway import Gateway

CFG = JudgeConfig(model="stub-nli", revision="r1", file_sha256="0" * 64)


def _pairs(n_sup: int = 20, n_over: int = 10, n_not: int = 10) -> list[Pair]:
    out = [Pair(f"s{i}", f"claim s{i}", "passage", "SUPPORTS", None) for i in range(n_sup)]
    out += [
        Pair(f"o{i}", f"claim o{i}", "passage", "DOES NOT", "OVERSTATES") for i in range(n_over)
    ]
    out += [
        Pair(f"n{i}", f"claim n{i}", "passage", "DOES NOT", "NOT IN PASSAGE") for i in range(n_not)
    ]
    return out


def _score_by_label(p: Pair) -> RawJudgement:
    """A judge that scores supported pairs high and the rest low, with one error each way."""
    high = p.label == "SUPPORTS"
    if p.pair_id in ("s0", "o0"):
        high = not high
    return RawJudgement(score=0.9 if high else 0.1, sentence="passage", abstain=None)


def test_the_split_is_deterministic_stratified_and_disjoint():
    pairs = _pairs()
    dev, held = split_halves(pairs)
    again = split_halves(list(reversed(pairs)))
    assert {p.pair_id for p in dev} == {p.pair_id for p in again[0]}
    assert not {p.pair_id for p in dev} & {p.pair_id for p in held}
    assert len(dev) + len(held) == len(pairs)
    for label in ("SUPPORTS", "DOES NOT"):
        a = sum(p.label == label for p in dev)
        b = sum(p.label == label for p in held)
        assert abs(a - b) <= 1
    for reason in ("OVERSTATES", "NOT IN PASSAGE"):
        a = sum(p.reason == reason for p in dev)
        b = sum(p.reason == reason for p in held)
        assert abs(a - b) <= 1


def test_the_threshold_separates_the_development_half():
    dev = [(p, _score_by_label(p).score) for p in _pairs()[:40]]
    t = choose_threshold([(p, s) for p, s in dev if s is not None])
    assert 0.1 < t <= 0.9


def test_the_threshold_is_fixed_on_the_development_half_only(tmp_path: Path, clock: FixedClock):
    pairs = _pairs()
    _dev, held = split_halves(pairs)
    base = _run(tmp_path / "a", clock, pairs, _score_by_label)
    flipped = {p.pair_id for p in held}

    def tampered(p: Pair) -> RawJudgement:  # change only the held-out scores
        raw = _score_by_label(p)
        if p.pair_id in flipped and raw.score is not None:
            return RawJudgement(score=1 - raw.score, sentence="passage", abstain=None)
        return raw

    other = _run(tmp_path / "b", clock, pairs, tampered)
    assert other["threshold"] == base["threshold"]
    assert other["sensitivity"] != base["sensitivity"]


def _run(root: Path, clock: FixedClock, pairs: list[Pair], scorer) -> dict:  # type: ignore[no-untyped-def]
    rig = make_rig(root, clock)
    return calibrate(
        pairs,
        scorer,
        config=CFG,
        set_id="toy",
        set_date="2026-11-28",
        set_licence="test",
        clock=clock,
    ).as_record() | {"_gw": rig.run_id}


def test_rates_come_from_the_held_out_half_with_counts_and_intervals(
    tmp_path: Path, clock: FixedClock
):
    pairs = _pairs()
    dev, held = split_halves(pairs)
    rec = _run(tmp_path, clock, pairs, _score_by_label)
    pos_held = [p for p in held if p.label != "SUPPORTS"]
    neg_held = [p for p in held if p.label == "SUPPORTS"]
    sens = rec["sensitivity"]
    assert sens["of"] == len(pos_held)
    assert sens["caught"] == sum(_score_by_label(p).score < rec["threshold"] for p in pos_held)
    fa = rec["false_alarm"]
    assert fa["of"] == len(neg_held)
    assert fa["caught"] == sum(_score_by_label(p).score < rec["threshold"] for p in neg_held)
    for r in (sens, fa, rec["sensitivity_overstates"]):
        assert set(r) == {"caught", "of", "rate", "ci95_low", "ci95_high"}
        assert 0 <= r["ci95_low"] <= r["rate"] <= r["ci95_high"] <= 1
    assert rec["sensitivity_overstates"]["of"] == sum(p.reason == "OVERSTATES" for p in held)
    assert set(rec["by_reason"]) == {"OVERSTATES", "NOT IN PASSAGE"}
    assert rec["heldout_n"] == len(held) and rec["dev_n"] == len(dev)


def test_abstentions_are_their_own_rate_not_a_catch_or_a_false_alarm(
    tmp_path: Path, clock: FixedClock
):
    pairs = _pairs()

    def abstaining(p: Pair) -> RawJudgement:
        if p.pair_id in ("o1", "o2", "o3", "o4", "o5", "s1", "s2", "s3"):
            return RawJudgement(score=None, sentence="", abstain="empty output")
        return _score_by_label(p)

    rec = _run(tmp_path, clock, pairs, abstaining)
    _, held = split_halves(pairs)
    n_abs = sum(p.pair_id in ("o1", "o2", "o3", "o4", "o5", "s1", "s2", "s3") for p in held)
    assert rec["abstention"]["caught"] == n_abs and rec["abstention"]["of"] == len(held)
    pos = [p for p in held if p.label != "SUPPORTS"]
    abst_pos = sum(p.pair_id in ("o1", "o2", "o3", "o4", "o5") for p in pos)
    assert rec["sensitivity"]["of"] == len(pos)  # the denominator keeps the abstained plants
    assert rec["sensitivity"]["caught"] <= len(pos) - abst_pos


def test_every_calibration_stays_in_shadow(tmp_path: Path, clock: FixedClock):
    rec = _run(tmp_path, clock, _pairs(), _score_by_label)
    assert rec["passes"] == "no"
    assert "D3" in rec["threshold_ref"] and "shadow" in rec["threshold_ref"]
    assert rec["label_agreement"] is None
    assert rec["config_hash"] == CFG.hash()
    assert rec["set_licence"] == "test" and rec["set_date"] == "2026-11-28"
    assert len(rec["set_hash"]) == 64


def test_the_set_hash_follows_the_pairs(tmp_path: Path, clock: FixedClock):
    a = _run(tmp_path / "a", clock, _pairs(), _score_by_label)
    b = _run(tmp_path / "b", clock, _pairs(n_sup=21), _score_by_label)
    assert a["set_hash"] != b["set_hash"]
    assert a["set_hash"] == _run(tmp_path / "c", clock, _pairs(), _score_by_label)["set_hash"]


def test_too_small_a_set_is_refused(clock: FixedClock):
    with pytest.raises(ValueError, match="at least"):
        calibrate(
            _pairs(2, 1, 1),
            _score_by_label,
            config=CFG,
            set_id="tiny",
            set_date="d",
            set_licence="l",
            clock=clock,
        )


def test_a_run_is_stored_and_found_only_for_its_own_configuration(
    tmp_path: Path, clock: FixedClock
):
    rig = make_rig(tmp_path, clock)
    store = CalibrationStore(rig.profile, clock)
    run = calibrate(
        _pairs(),
        _score_by_label,
        config=CFG,
        set_id="toy",
        set_date="d",
        set_licence="l",
        clock=clock,
    )
    store.append(run)
    found = store.latest(CFG.hash())
    assert found is not None and found.calibration_id == run.calibration_id
    assert found.threshold == run.threshold
    other = JudgeConfig(model="stub-nli", revision="r2", file_sha256="0" * 64)
    assert store.latest(other.hash()) is None


def test_the_gateway_runs_a_named_model_for_measurement(tmp_path: Path, clock: FixedClock):
    """Quality runs need a model that has no record yet: measurement is ledgered and capped."""
    rig = make_rig(tmp_path, clock)
    gw: Gateway = rig.gateway
    out = gw.call_model("small", "support_judge", "{}", max_output_tokens=20)
    assert out.model == "small" and rig.small.prompts == ["{}"]
    row = rig.spend_rows()[-1]
    assert row["measurement"] is True and row["task_type"] == "support_judge"
    with pytest.raises(Exception, match="no model named"):
        gw.call_model("nope", "support_judge", "{}", max_output_tokens=20)
