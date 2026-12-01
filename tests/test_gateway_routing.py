"""GW routing (KH-43, D33): the smallest local model whose quality record is adequate; then the
next larger; the logged-in CLI only when no local model qualifies and D7 lets text leave the
machine. Each step up is recorded with its reason. Stubs only: no real model is called."""

from __future__ import annotations

from pathlib import Path

import pytest
from gw_rig import make_rig

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.gateway import NoBackend, NoRoute


def test_adequate_on_the_small_model_never_reaches_the_large_one_or_the_cli(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    rig.quality.record("extract", "small", caught=19, of=20, threshold=0.9)
    rig.quality.record("extract", "large", caught=20, of=20, threshold=0.9)
    for _ in range(3):
        res = rig.gateway.call("extract", "p", max_output_tokens=50)
        assert res.model == "small" and res.route == "local" and res.text == "ok"
    assert len(rig.small.prompts) == 3
    assert rig.large.prompts == [] and rig.cli.prompts == []
    assert all(r["escalations"] == [] for r in rig.spend_rows())


def test_an_inadequate_small_record_escalates_to_the_large_one_with_the_reason(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    rig.quality.record("extract", "small", caught=14, of=20, threshold=0.9)
    rig.quality.record("extract", "large", caught=19, of=20, threshold=0.9)
    res = rig.gateway.call("extract", "p", max_output_tokens=50)
    assert res.model == "large" and rig.small.prompts == [] and rig.cli.prompts == []
    (row,) = rig.spend_rows()
    (esc,) = row["escalations"]
    assert esc["from"] == "small" and esc["to"] == "large"
    assert "14/20" in esc["reason"] and "0.9" in esc["reason"]


def test_a_missing_record_is_a_reason_to_go_up_and_is_named(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "large", caught=20, of=20, threshold=0.9)  # none for small
    res = rig.gateway.call("extract", "p", max_output_tokens=50)
    assert res.model == "large"
    (esc,) = rig.spend_rows()[0]["escalations"]
    assert "no quality record" in esc["reason"] and "small" in esc["reason"]


def test_no_local_record_and_the_cli_not_permitted_refuses_and_names_the_missing_record(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=False)  # D7 default
    with pytest.raises(NoRoute) as exc:
        rig.gateway.call("extract", "p", max_output_tokens=50)
    msg = str(exc.value)
    assert "no quality record" in msg and "small" in msg and "large" in msg and "D7" in msg
    assert rig.small.prompts == rig.large.prompts == rig.cli.prompts == []
    (row,) = rig.ledger()
    assert row["kind"] == "route_refused" and row["task_type"] == "extract"
    assert rig.spend_rows() == []  # a refused route is not a call


def test_with_no_local_model_adequate_and_the_cli_permitted_the_cli_is_used_with_both_reasons(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    rig.quality.record("extract", "small", caught=3, of=20, threshold=0.9)
    rig.quality.record("extract", "large", caught=12, of=20, threshold=0.9)
    res = rig.gateway.call("extract", "p", max_output_tokens=50)
    assert res.route == "cli" and res.model == "cli"
    assert rig.small.prompts == [] and rig.large.prompts == []
    (row,) = rig.spend_rows()
    assert [(e["from"], e["to"]) for e in row["escalations"]] == [
        ("small", "large"),
        ("large", "cli"),
    ]
    assert "D7" in row["escalations"][1]["reason"]


def test_a_record_is_per_task_type(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "small", caught=20, of=20, threshold=0.9)
    assert rig.gateway.route("extract").model == "small"
    with pytest.raises(NoRoute):
        rig.gateway.route("summarise")


def test_the_latest_record_for_a_task_and_model_governs(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "small", caught=20, of=20, threshold=0.9)
    clock.advance_seconds(60)
    rig.quality.record("extract", "small", caught=5, of=20, threshold=0.9)  # re-measured: worse
    with pytest.raises(NoRoute):
        rig.gateway.route("extract")


def test_a_record_with_no_cases_is_not_adequate(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "small", caught=0, of=0, threshold=0.9)
    with pytest.raises(NoRoute):
        rig.gateway.route("extract")


def test_the_stub_route_runs_a_task_with_no_record(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, stub_route=True)
    res = rig.gateway.call("extract", "p", max_output_tokens=50)
    assert res.route == "stub" and rig.stub.prompts == ["p"]
    assert rig.small.prompts == rig.large.prompts == rig.cli.prompts == []
    assert rig.spend_rows()[0]["route"] == "stub"


def test_a_model_with_no_backend_is_refused_before_anything_is_called(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.runtime.gateway import Gateway

    rig = make_rig(tmp_path, clock)
    rig.quality.record("extract", "small", caught=20, of=20, threshold=0.9)
    bare = Gateway(
        rig.profile,
        quality=rig.quality,
        backends={},
        clock=clock,
        run_id=rig.run_id,
        cap_tokens=1000,
    )
    with pytest.raises(NoBackend, match="small"):
        bare.call("extract", "p", max_output_tokens=10)


def test_the_routing_table_is_readable(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    rig.quality.record("extract", "small", caught=19, of=20, threshold=0.9)
    rig.quality.record("wiki", "large", caught=19, of=20, threshold=0.9)
    table = rig.gateway.table(["extract", "wiki", "review"])
    assert table["extract"].model == "small"
    assert table["wiki"].model == "large" and table["wiki"].escalations[0].frm == "small"
    assert table["review"].route == "cli"
