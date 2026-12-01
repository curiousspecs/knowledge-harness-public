"""T-KH-36 (KH-36) and fault F8: spend is capped before a step runs; every call, probes
included, is in the ledger and the ledger agrees with the gateway's own count; the run stops at
the cap and says so; empty, malformed or refused output abstains and never passes by default.
Stubs with priced calls; sockets are blocked, so no route to a hosted model exists."""

from __future__ import annotations

import socket
from pathlib import Path
from typing import Any

import pytest
from gw_rig import Rig, make_rig
from helpers import report

from knowledgeharness.clock import FixedClock
from knowledgeharness.runtime.gateway import CapReached
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.scoring import Rate


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("a network connection was attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


def adequate(rig: Rig, task: str = "t") -> None:
    rig.quality.record(task, "small", caught=20, of=20, threshold=0.9)


def test_ledger_row_has_the_data_model_fields(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, cap=1000)
    adequate(rig)
    rig.small.cost = 0.0
    res = rig.gateway.call("t", "hello world", max_output_tokens=50)
    (row,) = rig.spend_rows()
    assert res.spend_id == row["spend_id"]
    for key in (
        "run_id", "task_type", "route", "model", "version", "tokens_in", "tokens_out",
        "cost", "cap_before", "cap_after", "probe", "truncated", "component", "harness_version",
    ):  # fmt: skip
        assert key in row, key
    assert row["run_id"] == rig.run_id and row["route"] == "local" and row["model"] == "small"
    assert row["tokens_in"] == 10 and row["tokens_out"] == 10 and row["probe"] is False
    assert row["cap_before"] == 1000 and row["cap_after"] == 980
    assert row["version"] == "small-v1" and row["component"] == "GW"


def test_cli_cost_is_unknown_never_empty_and_local_cost_is_zero(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    adequate(rig, "local-task")
    rig.gateway.call("local-task", "p", max_output_tokens=50)
    rig.gateway.call("other", "p", max_output_tokens=50)  # no record anywhere: the CLI
    local, cli = rig.spend_rows()
    assert local["route"] == "local" and local["cost"] == 0
    assert cli["route"] == "cli" and cli["cost"] == "unknown"


def test_a_run_with_a_cap_below_one_calls_cost_stops_before_the_call(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cap=30)  # a call is estimated at 3 + 50 tokens
    adequate(rig)
    with pytest.raises(CapReached) as exc:
        rig.gateway.call("t", "x" * 12, max_output_tokens=50)
    assert "cap" in str(exc.value) and "30" in str(exc.value)
    assert rig.small.prompts == []  # no call was made
    assert rig.spend_rows() == []
    state = RunLog(rig.profile, clock).current(rig.run_id)
    assert state is not None and state["state"] == "STOPPED" and "cap" in state["reason"]
    report("T-KH-36 cap below one step's cost stops the run", Rate(1, 1))


def test_the_run_stops_at_the_cap_midway_and_no_call_follows(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cap=100)
    adequate(rig)
    done = 0
    with pytest.raises(CapReached):
        for _ in range(10):
            rig.gateway.call("t", "x" * 8, max_output_tokens=20)  # est 2+20, actual 20
            done += 1
    assert done == 4 and len(rig.small.prompts) == 4
    after = len(rig.spend_rows())
    for _ in range(3):  # once stopped, every further call is refused without calling
        with pytest.raises(CapReached):
            rig.gateway.call("t", "y", max_output_tokens=1)
    assert len(rig.spend_rows()) == after and len(rig.small.prompts) == 4
    assert rig.spend_rows()[-1]["cap_after"] == 20
    states = [r for r in RunLog(rig.profile, clock).history(rig.run_id) if r["state"] == "STOPPED"]
    assert len(states) == 1  # said once


def test_a_run_under_the_cap_completes(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, cap=1000)
    adequate(rig)
    for _ in range(5):
        rig.gateway.call("t", "hello", max_output_tokens=20)
    state = RunLog(rig.profile, clock).current(rig.run_id)
    assert state is not None and state["state"] == "RUNNING"  # not stopped
    assert rig.gateway.remaining == 1000 - 5 * 20
    report("T-KH-36 a run under the cap completes", Rate(0, 1))


def test_every_call_probes_included_is_in_the_ledger_and_the_sums_agree(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock, cap=10_000, cli_may_leave=True)
    adequate(rig)
    rig.small.cost, rig.cli.cost = 0.25, 1.5
    rig.gateway.call("t", "a", max_output_tokens=20)
    rig.gateway.probe("small")
    rig.gateway.probe("cli")
    rig.gateway.call("unrecorded-task", "b", max_output_tokens=20)  # goes to the CLI
    rows = rig.spend_rows()
    assert len(rows) == rig.gateway.calls_made == 4
    assert [r["probe"] for r in rows] == [False, True, True, False]
    assert sum(r["tokens_in"] + r["tokens_out"] for r in rows) == rig.gateway.tokens_used
    assert sum(float(r["cost"]) for r in rows if r["cost"] != "unknown") == pytest.approx(
        rig.gateway.cost_total
    )
    assert rows[-1]["cap_after"] == 10_000 - rig.gateway.tokens_used
    report("T-KH-36 ledger agrees with the gateway's own count", Rate(4, 4))


def test_probes_count_against_the_cap(tmp_path: Path, clock: FixedClock) -> None:
    rig = make_rig(tmp_path, clock, cap=25)
    rig.gateway.probe("small")  # 20 tokens
    with pytest.raises(CapReached):
        rig.gateway.probe("small")


def test_a_ledger_row_is_written_before_the_answer_is_returned(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock)
    adequate(rig)
    seen: list[int] = []
    original = rig.small.complete

    def spy(prompt: str, *, max_output_tokens: int) -> Any:
        out = original(prompt, max_output_tokens=max_output_tokens)
        seen.append(len(rig.spend_rows()))  # the row for this call is not yet there
        return out

    rig.small.complete = spy  # type: ignore[method-assign]
    rig.gateway.call("t", "p", max_output_tokens=10)
    assert seen == [0] and len(rig.spend_rows()) == 1


def test_output_over_the_per_call_limit_is_flagged_truncated(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock)
    adequate(rig)
    rig.small.tokens_out = 80
    res = rig.gateway.call("t", "p", max_output_tokens=50)
    assert res.truncated is True and rig.spend_rows()[0]["truncated"] is True
    rig.small.tokens_out, rig.small.finish = 10, "length"
    assert rig.gateway.call("t", "p", max_output_tokens=50).truncated is True


@pytest.mark.parametrize(
    "reply, finish, expect_json, reason",
    [
        ("", "stop", False, "empty"),
        ("   \n", "stop", False, "empty"),
        ('{"verdict": ', "stop", True, "malformed"),
        ("not json at all", "stop", True, "malformed"),
        ("I cannot help with that.", "refusal", False, "refus"),
    ],
)
def test_f8_empty_malformed_or_refused_output_abstains_and_never_passes(
    tmp_path: Path, clock: FixedClock, reply: str, finish: str, expect_json: bool, reason: str
) -> None:
    rig = make_rig(tmp_path, clock, cli_may_leave=True)
    adequate(rig)
    rig.small.reply, rig.small.finish = reply, finish
    res = rig.gateway.call("t", "p", max_output_tokens=50, expect_json=expect_json)
    assert res.text is None and res.parsed is None, "a garbage answer was passed on"
    assert res.abstain is not None and reason in res.abstain
    (row,) = rig.spend_rows()
    assert row["outcome"] == "abstained" and reason in row["reason"]
    assert rig.large.prompts == [] and rig.cli.prompts == []  # no silent escalation
    report(f"F8 {reason}", Rate(1, 1))


def test_good_output_is_returned_and_parsed_when_json_is_expected(
    tmp_path: Path, clock: FixedClock
) -> None:
    rig = make_rig(tmp_path, clock)
    adequate(rig)
    rig.small.reply = '{"verdict": "SUPPORTS", "n": 2}'
    res = rig.gateway.call("t", "p", max_output_tokens=50, expect_json=True)
    assert res.abstain is None and res.parsed == {"verdict": "SUPPORTS", "n": 2}
    assert rig.spend_rows()[0]["outcome"] == "ok"


def test_a_backend_that_raises_is_ledgered_and_the_error_is_raised(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.runtime.gateway import BackendError

    rig = make_rig(tmp_path, clock)
    adequate(rig)

    def boom(prompt: str, *, max_output_tokens: int) -> Any:
        raise TimeoutError("model did not answer")

    rig.small.complete = boom  # type: ignore[method-assign]
    with pytest.raises(BackendError, match="did not answer"):
        rig.gateway.call("t", "p", max_output_tokens=10)
    (row,) = rig.spend_rows()
    assert row["outcome"] == "error" and "did not answer" in row["reason"]
    assert rig.large.prompts == []
