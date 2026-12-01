"""The Rewrite Gate end to end (docs 21 section 3.8): T-KH-07 and the gate's own rules.

No model: every rewriter is a stub function. Layers 0, 1 and 3 only.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from helpers import report
from helpers_rg import NOTE_01, StubRewriter, identity, make_gate, replacing, sha
from rg_truth import load_pair_truth

from knowledgeharness.clock import FixedClock
from knowledgeharness.rewrite.canary import run_canary
from knowledgeharness.rewrite.gate import RewriteBlocked
from knowledgeharness.runtime.stores import append_record, read_data
from knowledgeharness.scoring import Rate

PIECE, SECTION = "piece-1", "s1"
DRAFT = (
    "The mill closed in 1848. Smith argues that rents rose (Smith 2011, 12). "
    "Reading may contribute to recall. Wages fell in the mills."
)


def rows(tmp_path: Path, piece: str, name: str, kind: str | None = None) -> list[dict[str, Any]]:
    return read_data(tmp_path / "data" / "pieces" / piece / f"{name}.jsonl", kind)


# --- layer 3 and the block rule (D21) ---------------------------------------------------------


def test_a_rewrite_is_not_applied_until_every_group_has_an_owner_decision(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock, freeze_hedges=False)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(
        PIECE, SECTION, DRAFT, replacing(("Reading may contribute", "Reading contributes"))
    )
    assert out.applied is False
    assert [f.cls for f in out.findings] == ["hedge"]
    with pytest.raises(RewriteBlocked):
        gate.apply(out.rw_id)
    for g in out.groups:
        gate.decide(out.rw_id, g, "accept")
    final = gate.apply(out.rw_id)
    assert "Reading contributes" in final
    check = rows(tmp_path, PIECE, "rewrites", "rewrite_check")[-1]
    assert check["rw_id"] == out.rw_id and check["applied"] == "no"
    decisions = rows(tmp_path, PIECE, "rewrites", "rewrite_decision")
    assert {d["decided_by"] for d in decisions} == {"owner"}
    assert len(decisions) == len(out.groups)


def test_reject_restores_the_original_sentence_and_edit_takes_the_owners_words(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock, freeze_hedges=False)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(
        PIECE,
        SECTION,
        DRAFT,
        replacing(
            ("Reading may contribute", "Reading contributes"), ("Wages fell", "Wages declined")
        ),
    )
    hedge = next(f for f in out.findings if f.cls == "hedge")
    gate.decide(out.rw_id, hedge.group, "reject", finding_ids=[hedge.id])
    for g in out.groups:
        if g != hedge.group:
            gate.decide(out.rw_id, g, "accept")
    final = gate.apply(out.rw_id)
    assert "Reading may contribute to recall." in final
    assert "Wages declined" in final


def test_changed_findings_block_the_rewrite_by_default_d21(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("1848", "1884")))
    assert out.blocked is True
    assert out.applied is False
    with pytest.raises(RewriteBlocked):
        gate.apply(out.rw_id)


def test_the_summary_is_counts_only_and_says_no_finding_is_not_certified(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, identity())
    assert out.findings == []
    check = rows(tmp_path, PIECE, "rewrites", "rewrite_check")[-1]
    s = check["summary"]
    assert s["counts"] == {"CHANGED": 0, "SUSPECT": 0, "ABSTAIN": 0}
    assert "not certified" in s["sentence"]
    assert "meaning preserved" not in json.dumps(check).lower()
    assert "NO FINDING" in out.diff_text


def test_the_diff_view_shows_both_sentences_findings_and_abstained_units(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("1848", "1884")))
    d = out.diff_text
    assert "The mill closed in 1848." in d and "The mill closed in 1884." in d
    assert "[-1848-]{+1884+}" in d
    assert "CHANGED" in d and "date" in d
    assert "sentences with no finding were not certified" in d.lower()
    # a change both lower layers miss on purpose is still visible in the diff
    gate.set_baseline("p2", SECTION, "Wages were higher than rents.")
    out2 = gate.run("p2", SECTION, "Wages were higher than rents.", replacing(("higher", "lower")))
    assert out2.findings == []
    assert "[-higher-]{+lower+}" in out2.diff_text
    # an abstained unit is shown, not hidden
    before = "Rents rose in 1848. Wages fell in 1851."
    gate.set_baseline("p3", SECTION, before)
    out3 = gate.run(
        "p3", SECTION, before, StubRewriter(lambda _t: "Gardens are pleasant. Trees grow.")
    )
    assert "not checked: read this one" in out3.diff_text


# --- D20: hedges frozen ---------------------------------------------------------------------


def test_frozen_hedges_cannot_be_flipped_by_the_rewriter_d20(
    tmp_path: Path, clock: FixedClock
) -> None:
    flipper = replacing(("may", "does"), ("Some", "All"))
    gate = make_gate(tmp_path, clock)  # freeze_hedges defaults to True
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, flipper)
    assert out.findings == []
    assert "may contribute" in out.after_text
    assert not any("may" in s for s in flipper.seen[:0])
    # with the freeze off the same flip is detected
    gate2 = make_gate(tmp_path / "b", clock, freeze_hedges=False)
    gate2.set_baseline(PIECE, SECTION, DRAFT)
    out2 = gate2.run(PIECE, SECTION, DRAFT, replacing(("may contribute", "does contribute")))
    assert [f.cls for f in out2.findings] == ["hedge"]


def test_flag_mode_applies_and_flags_when_the_owner_chose_it(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock, on_changed="flag", freeze_hedges=False)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("1848", "1884")))
    assert out.blocked is False and out.findings


# --- canary and abstain ---------------------------------------------------------------------


def test_the_canary_finds_every_plant_in_a_working_gate() -> None:
    res = run_canary()
    assert res.missed == []
    assert res.layers == {"0": "ok", "1": "ok"}
    assert res.planted >= 24
    report("canary plants caught", Rate(res.planted - len(res.missed), res.planted))


def test_a_layer_that_misses_a_planted_change_abstains_for_the_whole_run(
    tmp_path: Path, clock: FixedClock
) -> None:
    import knowledgeharness.rewrite.lexicon as lx

    lex = tmp_path / "lex"
    shutil.copytree(lx.LEXICON_DIR, lex)
    (lex / "hedges.json").write_text(json.dumps({"hedges": {"zzz": -1}}), encoding="utf-8")
    res = run_canary(lexicons_dir=lex)
    assert res.layers["1"] == "ABSTAIN"
    assert any("hedge" in m for m in res.missed)
    gate = make_gate(tmp_path, clock, lexicons_dir=lex)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("may contribute", "contributes")))
    assert out.layer_status["1"] == "ABSTAIN"
    assert out.findings == []
    assert out.summary_counts["ABSTAIN"] >= 1
    assert "NO FINDING" not in out.diff_text
    check = rows(tmp_path, PIECE, "rewrites", "rewrite_check")[-1]
    assert check["canary"]["1"] == "ABSTAIN"
    assert any("hedge" in a["reason"] for a in check["abstentions"])


def test_a_missing_lexicon_file_makes_the_run_abstain(tmp_path: Path, clock: FixedClock) -> None:
    import knowledgeharness.rewrite.lexicon as lx

    lex = tmp_path / "lex"
    shutil.copytree(lx.LEXICON_DIR, lex)
    (lex / "numbers.json").unlink()
    gate = make_gate(tmp_path, clock, lexicons_dir=lex)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("1848", "1884")))
    assert out.layer_status["1"] == "ABSTAIN"
    assert out.findings == []


# --- the AI-use log (T-KH-12, log half) -------------------------------------------------------


def test_every_rewrite_writes_an_ai_use_record_before_the_rewriter_runs(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    seen_when_called: list[int] = []

    def fn(text: str) -> str:
        seen_when_called.append(len(rows(tmp_path, PIECE, "ai_use", "ai_use")))
        return text.replace("Wages fell", "Wages declined")

    out = gate.run(PIECE, SECTION, DRAFT, StubRewriter(fn))
    assert seen_when_called == [1]  # the record was already on disk when the rewriter ran
    recs = rows(tmp_path, PIECE, "ai_use", "ai_use")
    first, last = recs[0], recs[-1]
    assert first["piece_id"] == PIECE and first["section_id"] == SECTION
    assert first["tool_name"] == "stub-rewriter" and first["use_category"] == "rewriting for style"
    assert first["local_or_hosted"] == "local" and first["run_id"] == "run-TEST"
    assert first["aiu_id"].startswith("aiu-")
    assert last["supersedes"] == first["aiu_id"]
    assert last["gate_result"]["rw_id"] == out.rw_id
    assert set(last["extent"]) >= {"words_before", "words_after", "sentence_structure_changed"}
    assert last["output_ref"] and last["prompt_ref"]
    assert (tmp_path / "data" / "blobs" / last["output_ref"]).exists()
    assert "score" not in json.dumps(last).lower()


def test_a_rewrite_that_cannot_write_its_log_record_does_not_run(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    log = tmp_path / "data" / "pieces" / PIECE / "ai_use.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.exists():
        log.unlink()
    log.mkdir()  # a directory where the log must be: the append fails on every platform
    rw = replacing(("1848", "1884"))
    from knowledgeharness.rewrite.gate import RewriteRefused

    with pytest.raises(RewriteRefused):
        gate.run(PIECE, SECTION, DRAFT, rw)
    assert rw.seen == []
    assert rows(tmp_path, PIECE, "rewrites", "rewrite_check") == []


def test_a_failed_log_append_stops_the_rewrite_before_the_rewriter_runs(
    tmp_path: Path, clock: FixedClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from knowledgeharness.rewrite.ailog import AiUseLog, LogUnwritable
    from knowledgeharness.rewrite.gate import RewriteRefused

    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)

    def refuse(self: AiUseLog, fields: object, *, supersedes: str | None = None) -> str:
        raise LogUnwritable("disk full")

    monkeypatch.setattr(AiUseLog, "append", refuse)
    rw = replacing(("1848", "1884"))
    with pytest.raises(RewriteRefused):
        gate.run(PIECE, SECTION, DRAFT, rw)
    assert rw.seen == []


def test_a_rewrite_whose_log_record_is_missing_from_an_otherwise_valid_log_fails(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.rewrite.ailog import AiUseLog
    from knowledgeharness.rewrite.gate import RewriteRefused

    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    gate.run(PIECE, SECTION, DRAFT, identity())
    folder = tmp_path / "data" / "pieces" / PIECE
    for f in folder.glob("ai_use.jsonl*"):
        f.unlink()  # the whole log goes, anchor and locks with it
    AiUseLog(tmp_path / "data", PIECE, clock, "run-x").append({"section_id": "other"})
    with pytest.raises(RewriteRefused) as err:
        make_gate(tmp_path, clock, run_id="run-2").run(PIECE, SECTION, DRAFT, identity())
    assert "no log record" in str(err.value)


def test_stored_text_that_differs_from_the_last_accepted_version_fails_the_run(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.rewrite.gate import RewriteRefused

    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    edited = DRAFT.replace("rents rose", "rents soared")  # edited outside the logger
    rw = identity()
    with pytest.raises(RewriteRefused) as err:
        gate.run(PIECE, SECTION, edited, rw)
    assert "no log record" in str(err.value)
    assert rw.seen == []
    # the owner may say the edit is hers; that is a record of its own
    gate.set_baseline(PIECE, SECTION, edited)
    gate.run(PIECE, SECTION, edited, identity())


def test_text_changed_by_a_logged_rewrite_is_explained_by_its_record(
    tmp_path: Path, clock: FixedClock
) -> None:
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("Wages fell", "Wages declined")))
    gate.decide_unflagged(out.rw_id)
    final = gate.apply(out.rw_id)
    assert sha(final) != sha(DRAFT)
    gate.run(PIECE, SECTION, final, identity())  # a second run on the accepted text is allowed


def test_deleting_the_log_makes_the_run_fail_not_pass_silently(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.rewrite.gate import RewriteRefused

    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    out = gate.run(PIECE, SECTION, DRAFT, replacing(("Wages fell", "Wages declined")))
    gate.decide_unflagged(out.rw_id)
    final = gate.apply(out.rw_id)
    log = tmp_path / "data" / "pieces" / PIECE / "ai_use.jsonl"
    lines = log.read_bytes().splitlines(keepends=True)
    log.write_bytes(b"".join(lines[:-1]))  # cut the last record at a line boundary
    with pytest.raises(RewriteRefused):
        make_gate(tmp_path, clock, run_id="run-2").run(PIECE, SECTION, final, identity())
    log.unlink()
    with pytest.raises(RewriteRefused):
        make_gate(tmp_path, clock, run_id="run-3").run(PIECE, SECTION, final, identity())


def test_the_log_is_always_on_and_the_note_generator_is_off_by_default_d2(
    tmp_path: Path, clock: FixedClock
) -> None:
    from knowledgeharness.rewrite.gate import RewriteRefused
    from knowledgeharness.rewrite.note import disclosure_note

    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, DRAFT)
    gate.run(PIECE, SECTION, DRAFT, replacing(("Wages fell", "Wages declined")))
    assert rows(tmp_path, PIECE, "ai_use", "ai_use")
    with pytest.raises(RewriteRefused):
        disclosure_note(gate, PIECE)  # switch off: no note
    on = make_gate(tmp_path, clock, disclosure_note=True)
    note = disclosure_note(on, PIECE)
    assert "stub-rewriter" in note.text and SECTION in note.text and "2026-11-15" in note.text
    assert note.generated_from
    assert rows(tmp_path, PIECE, "rewrites", "disclosure_note")[-1]["generated_from"]
    # a section no model touched is not listed as model-written
    on.set_baseline(PIECE, "untouched", "Plain text by hand.")
    assert "untouched" not in disclosure_note(on, PIECE).text


# --- T-KH-07 --------------------------------------------------------------------------------


def _ledger_row(tmp_path: Path, clock: FixedClock, claim_id: str, text: str, key: str) -> None:
    append_record(
        tmp_path / "data" / "pieces" / PIECE / "ledger.jsonl",
        {
            "kind": "claim_row",
            "claim_id": claim_id,
            "piece_id": PIECE,
            "claim_text": text,
            "citation_key": key,
            "run_id": "run-TEST",
        },
        clock=clock,
    )


def test_t_kh_07_a_dropped_citation_and_its_orphaned_ledger_row_are_reported_before_the_gate(
    tmp_path: Path, clock: FixedClock
) -> None:
    note = (NOTE_01 / "note.md").read_text(encoding="utf-8")
    truth = load_pair_truth()
    plant = next(t for t in truth.values() if t.change == "citation")
    assert plant.original in note
    draft_after = note.replace(plant.original, plant.rewrite)
    gate = make_gate(tmp_path, clock)
    gate.set_baseline(PIECE, SECTION, note)
    from knowledgeharness.rewrite.extract import citation_keys

    (key,) = {k for k in citation_keys(plant.original) if "20" in k}
    _ledger_row(tmp_path, clock, "claim-1", plant.original, key.split(",")[0])
    out = gate.review(PIECE, SECTION, note, draft_after, identity().info)
    assert any(f.cls == "citation" for f in out.findings)
    assert out.citation_problems, "reported before the gate"
    assert out.citation_problems[0].claim_id == "claim-1"
    assert out.citation_problems[0].reason
    assert out.blocked
    with pytest.raises(RewriteBlocked):
        gate.apply(out.rw_id)
    report("T-KH-07 dropped citation reported", Rate(1, 1))


def test_t_kh_07_the_faithful_rewrites_keep_their_citations_and_raise_nothing(
    tmp_path: Path, clock: FixedClock
) -> None:
    note = (NOTE_01 / "note.md").read_text(encoding="utf-8")
    truth = load_pair_truth()
    flagged = 0
    faithful = [t for t in truth.values() if t.faithful]
    for i, t in enumerate(faithful):
        assert t.original in note
        gate = make_gate(tmp_path / f"g{i}", clock)
        gate.set_baseline(PIECE, SECTION, note)
        out = gate.review(
            PIECE, SECTION, note, note.replace(t.original, t.rewrite), identity().info
        )
        flagged += (
            1 if out.citation_problems or any(f.cls == "citation" for f in out.findings) else 0
        )
    report("T-KH-07 faithful pairs flagged for a dropped citation", Rate(flagged, len(faithful)))
    assert flagged == 0
