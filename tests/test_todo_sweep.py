"""KH-63 exit: every planted fault in `todo-01` is reported, and the clean negatives are not.

Plants 1 (close with no evidence) and 4 (moved event) are in `test_todo_lint_t_kh_19.py` and
`test_calendar_drift_t_kh_24.py`; this file takes plants 2 and 3 and the whole-fixture count.
"""

from __future__ import annotations

from pathlib import Path

from helpers import report
from helpers_todos import FX_LIST, line_of, list_text, make_store
from todo_truth import clean, plant, plant_count, plants_of_type

from knowledgeharness.scoring import Rate
from knowledgeharness.todos import SweepFinding


def kinds(found: list[SweepFinding], kind: str) -> list[SweepFinding]:
    return [f for f in found if f.kind == kind]


def test_the_near_duplicate_is_reported_naming_both_tasks(tmp_path: Path) -> None:
    found = make_store(tmp_path).sweep().findings
    (p2,) = plants_of_type("NEAR_DUPLICATE")
    near = kinds(found, "NEAR-DUPLICATE")
    assert [set(f.task_ids) for f in near] == [set(p2["tasks"])]
    assert near[0].data["jaccard"] == "0.80" and p2["word_jaccard"] == 0.8
    report("T-KH-19 near-duplicate reported", Rate(len(near), 1))


def test_the_clean_pairs_are_not_near_duplicates_and_shared_sources_are_allowed(
    tmp_path: Path,
) -> None:
    found = make_store(tmp_path).sweep().findings
    pairs = [set(f.task_ids) for f in kinds(found, "NEAR-DUPLICATE")]
    for a, b in clean("not_near_duplicate"):
        assert {a, b} not in pairs
    # FX-005 and FX-008 carry the same talk: source, which the one-per-source rule allows
    assert kinds(found, "DUPLICATE-SOURCE") == []
    assert kinds(found, "DUPLICATE-CAL") == []
    report(
        "T-KH-19 clean pairs quiet",
        Rate(len(clean("not_near_duplicate")), len(clean("not_near_duplicate"))),
    )


def test_the_overdue_gate_is_reported_with_the_follow_up_it_needs(tmp_path: Path) -> None:
    found = make_store(tmp_path).sweep().findings
    (p3,) = plants_of_type("OVERDUE_GATE")
    overdue = kinds(found, "OVERDUE-GATE")
    assert [f.task_ids for f in overdue] == [(p3["gate"],)]
    assert overdue[0].data["days_overdue"] == str(p3["days_overdue"]) == "7"
    assert overdue[0].data["followup_due"] == p3["expected_followup"]["due"]
    for ok in clean("gate_not_overdue"):
        assert all(ok not in f.task_ids for f in overdue)
    report("T-KH-19 overdue gate reported", Rate(len(overdue), 1))


def test_once_the_follow_up_exists_the_gate_is_no_longer_unhandled(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    assert kinds(store.sweep().findings, "OVERDUE-GATE") == []


def test_a_second_task_on_the_same_source_is_reported_by_the_sweep(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    path = store.folder / FX_LIST
    text = path.read_text(encoding="utf-8")
    line = line_of(text, "FX-006")
    twin = line.replace("FX-006", "FX-020").replace("photocopying quote", "microfilm reader")
    path.write_text(
        text.replace(line + "\n", line + "\n" + twin + "\n"), encoding="utf-8", newline=""
    )
    found = kinds(store.sweep().findings, "DUPLICATE-SOURCE")
    assert [set(f.task_ids) for f in found] == [{"FX-006", "FX-020"}]


def test_two_tasks_on_one_event_are_reported_unless_their_sources_differ(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    path = store.folder / FX_LIST
    text = path.read_text(encoding="utf-8")
    line = line_of(text, "FX-003")
    same_src = line.replace("FX-003", "FX-021").replace(
        "Prepare slides for the panel talk", "Print the panel handout"
    )
    other_src = same_src.replace("FX-021", "FX-022").replace(
        "@src:cal:evt-b02", "@src:mail:2026-11-14"
    )
    path.write_text(
        text.replace(line + "\n", "\n".join([line, same_src, other_src]) + "\n"),
        encoding="utf-8",
        newline="",
    )
    cal = kinds(store.sweep().findings, "DUPLICATE-CAL")
    assert [set(f.task_ids) for f in cal] == [
        {"FX-003", "FX-021"}
    ]  # FX-022 names a different source


def test_a_prerequisite_pair_is_not_a_duplicate(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    near = {frozenset(f.task_ids) for f in kinds(store.sweep().findings, "NEAR-DUPLICATE")}
    assert frozenset({"FX-007", "FX-009"}) not in near


def test_the_sweep_carries_the_lint_errors(tmp_path: Path) -> None:
    report_ = make_store(tmp_path).sweep()
    assert [f.task_id for f in report_.lint if f.level == "error"] == ["FX-014", "FX-014"]


def test_every_planted_fault_in_todo_01_is_reported(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    swept = store.sweep()
    reported = {
        "CLOSE_WITHOUT_EVIDENCE": any(
            f.task_id == plant("P1")["task"] and f.code == "closed-no-evidence" for f in swept.lint
        ),
        "NEAR_DUPLICATE": bool(kinds(swept.findings, "NEAR-DUPLICATE")),
        "OVERDUE_GATE": bool(kinds(swept.findings, "OVERDUE-GATE")),
    }
    # the fourth plant needs the calendar and is checked in test_calendar_drift_t_kh_24.py
    assert all(reported.values()), reported
    report(
        "KH-63 todo-01 plants reported by the to-do module",
        Rate(sum(reported.values()), plant_count() - 1),
    )
    assert text_unchanged(store)


def text_unchanged(store) -> bool:  # type: ignore[no-untyped-def]
    return "FX-017" not in list_text(store.folder)  # a sweep reads; it writes nothing
