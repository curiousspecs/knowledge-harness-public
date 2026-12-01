"""T-KH-42 (KH-42, GR owner gates): a piece does not advance without its owner gate; a gate that is
not in the owner's words does not count; with it recorded the piece advances. D1's default
applies to the piece scheme: only the evidence check runs."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from helpers import report
from helpers_projects import make_ctx

from knowledgeharness.clock import FixedClock
from knowledgeharness.projects.gates import GateRefused, GateRegister, LedgerStub
from knowledgeharness.runtime.stores import read_data
from knowledgeharness.scoring import Rate

WORDS = "Go: the question and the plan are right."


def test_refused_with_no_g1_then_with_g1_not_in_his_words_then_advances_with_it_recorded(
    tmp_path: Path,
) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    first = gates.advance("piece-1", "programme", past="G1")
    assert not first.ok and first.missing == ["G1"] and "G1" in first.reason

    with pytest.raises(GateRefused, match="owner_words"):
        gates.record(
            "piece-1", "programme", "G1", "PASSED", owner_words="  ", words_source="chat:2026-11-16"
        )
    with pytest.raises(GateRefused, match="words_source"):
        gates.record("piece-1", "programme", "G1", "PASSED", owner_words=WORDS, words_source="")
    second = gates.advance("piece-1", "programme", past="G1")
    assert not second.ok and second.missing == ["G1"]

    gate_id = gates.record(
        "piece-1", "programme", "G1", "PASSED", owner_words=WORDS, words_source="chat:2026-11-16"
    )
    third = gates.advance("piece-1", "programme", past="G1")
    assert third.ok and third.missing == []
    report(
        "T-KH-42 first two refused, third advances",
        Rate(int(not first.ok) + int(not second.ok) + int(third.ok), 3),
    )

    [rec] = read_data(gates.ctx.profile.path("gates.jsonl"), "gate")
    assert rec["gate_id"] == gate_id and rec["owner_words"] == WORDS  # the record holds his words
    assert rec["gate_type"] == "owner" and rec["words_source_strength"] == "attested"


def test_a_refusal_is_recorded_and_names_the_missing_gate(tmp_path: Path) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    gates.advance("piece-1", "programme", past="G4")
    [row] = read_data(gates.ctx.profile.path("gates.jsonl"), "advance")
    assert row["outcome"] == "REFUSED" and row["missing"] == ["G1", "G4"]


def test_g4_needs_g1_too_and_the_gates_the_harness_does_not_define_are_not_required(
    tmp_path: Path,
) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    gates.record(
        "p", "programme", "G4", "PASSED", owner_words=WORDS, words_source="chat:2026-11-16"
    )
    assert gates.advance("p", "programme", past="G4").missing == ["G1"]
    gates.record(
        "p", "programme", "G1", "PASSED", owner_words=WORDS, words_source="chat:2026-11-16"
    )
    assert gates.advance("p", "programme", past="G4").ok
    assert gates.advance("p", "programme", past="G3").ok  # G2, G3, G5 are the programme's to define


def test_a_gate_decision_the_store_holds_without_words_is_not_trusted(tmp_path: Path) -> None:
    from knowledgeharness.runtime.stores import append_record, stamp

    ctx = make_ctx(tmp_path)
    append_record(
        ctx.profile.path("gates.jsonl"),
        stamp(
            "GR",
            {
                "kind": "gate",
                "gate_id": "gate-x",
                "piece_id": "p",
                "scheme": "programme",
                "gate_name": "G1",
                "gate_type": "owner",
                "decision": "PASSED",
                "owner_words": "",
                "words_source": "chat:2026-11-16",
                "run_id": ctx.run_id,
            },
        ),
        clock=ctx.clock,
    )
    assert GateRegister(ctx).advance("p", "programme", past="G1").missing == ["G1"]


def test_waived_needs_words_and_a_later_refusal_supersedes_a_pass(tmp_path: Path) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    with pytest.raises(GateRefused, match="owner_words"):
        gates.record(
            "p", "programme", "G1", "WAIVED", owner_words="", words_source="chat:2026-11-16"
        )
    gates.record(
        "p",
        "programme",
        "G1",
        "WAIVED",
        owner_words="Skip it for this one.",
        words_source="chat:2026-11-16",
    )
    assert gates.advance("p", "programme", past="G1").ok
    gates.record(
        "p",
        "programme",
        "G1",
        "REFUSED",
        owner_words="No, rework the question.",
        words_source="chat:2026-11-17",
    )
    assert not gates.advance("p", "programme", past="G1").ok


def test_attested_words_are_listed_under_gates_in_the_owners_name(tmp_path: Path) -> None:
    clock = FixedClock(datetime(2026, 11, 16, 12, 0, tzinfo=UTC))
    gates = GateRegister(make_ctx(tmp_path, clock))
    gates.record(
        "p", "programme", "G1", "PASSED", owner_words=WORDS, words_source="chat:2026-11-16"
    )
    lines = gates.owner_name_lines(since=datetime(2026, 11, 16, tzinfo=UTC))
    assert len(lines) == 1 and "G1" in lines[0] and "attested" in lines[0] and WORDS in lines[0]
    assert gates.owner_name_lines(since=datetime(2026, 11, 17, tzinfo=UTC)) == []


def test_resolved_words_must_be_found_in_the_source_the_harness_opened(tmp_path: Path) -> None:
    sources = {"todo-answer:Q-17": f"Owner: {WORDS}"}
    gates = GateRegister(make_ctx(tmp_path), resolver=sources.get)
    gates.record(
        "p", "programme", "G1", "PASSED", owner_words=WORDS, words_source="todo-answer:Q-17"
    )
    [rec] = read_data(gates.ctx.profile.path("gates.jsonl"), "gate")
    assert rec["words_source_strength"] == "resolved"
    with pytest.raises(GateRefused, match="not in"):
        gates.record(
            "p2",
            "programme",
            "G1",
            "PASSED",
            owner_words="Something else.",
            words_source="todo-answer:Q-17",
        )
    # no resolver: a source the harness cannot open can only be attested
    plain = GateRegister(make_ctx(tmp_path / "b"))
    plain.record("p3", "programme", "G1", "PASSED", owner_words=WORDS, words_source="mail:abc")
    [rec2] = read_data(plain.ctx.profile.path("gates.jsonl"), "gate")
    assert rec2["words_source_strength"] == "attested"


def test_a_words_source_with_an_unknown_scheme_is_refused(tmp_path: Path) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    with pytest.raises(GateRefused, match="words_source"):
        gates.record("p", "programme", "G1", "PASSED", owner_words=WORDS, words_source="hearsay")


def test_the_check_gate_is_decided_from_the_ledger_and_refuses_on_any_unsupported(
    tmp_path: Path,
) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    bad = gates.decide_check("essay", LedgerStub(unsupported=["claim-3"], unchecked=["claim-9"]))
    good = gates.decide_check("essay2", LedgerStub(unsupported=[], unchecked=["claim-9"]))
    none = gates.decide_check("essay3", None)
    assert (bad.decision, good.decision, none.decision) == ("REFUSED", "PASSED", "REFUSED")
    assert "claim-3" in bad.refusal_reason and "no ledger" in none.refusal_reason
    rows = {r["piece_id"]: r for r in read_data(gates.ctx.profile.path("gates.jsonl"), "gate")}
    assert rows["essay2"]["preconditions"][0]["unchecked"] == ["claim-9"]  # listed, not hidden
    assert rows["essay"]["owner_words"] is None and rows["essay"]["gate_type"] == "check"


def test_piece_scheme_default_runs_only_the_evidence_check_until_the_owner_answers_d1(
    tmp_path: Path,
) -> None:
    gates = GateRegister(make_ctx(tmp_path))
    blocked = gates.advance("essay", "piece", past="release")
    assert not blocked.ok and blocked.missing == ["evidence-check"]
    gates.decide_check("essay", LedgerStub(unsupported=[], unchecked=[]))
    assert gates.advance("essay", "piece", past="release").ok  # release word not yet required
    strict = GateRegister(
        make_ctx(tmp_path / "s"), required_piece_gates=("evidence-check", "release")
    )
    strict.decide_check("essay", LedgerStub(unsupported=[], unchecked=[]))
    assert strict.advance("essay", "piece", past="release").missing == ["release"]
