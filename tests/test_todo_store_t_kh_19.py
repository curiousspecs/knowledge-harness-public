"""T-KH-19 / KH-19 as amended / KH-63: the to-do module's writes. Evidence and a closer to close,
owner-only edits, one task per source, near-duplicate refusal, gate cascades and follow-ups, a
lock, atomic writes and an automatic history. Every test works on a scratch copy of `todo-01`."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from helpers import report
from helpers_todos import FX_LIST, NOON, TODAY, line_of, list_text, make_store
from todo_truth import plant

from knowledgeharness.clock import FixedClock
from knowledgeharness.records.locking import FileLock
from knowledgeharness.scoring import Rate
from knowledgeharness.todos import TodoBusy, TodoRefused


def hand_edit(folder: Path, old: str, new: str) -> None:
    path = folder / FX_LIST
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="")


def refused(code: str, fn, *a, **kw) -> TodoRefused:  # type: ignore[no-untyped-def]
    with pytest.raises(TodoRefused) as info:
        fn(*a, **kw)
    assert info.value.code == code, info.value
    return info.value


# -- closing: evidence and a closer ---------------------------------------------------------


def test_a_close_with_no_evidence_is_refused_and_one_with_evidence_succeeds(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    before = (store.folder / FX_LIST).read_bytes()
    bad_closes: list[dict[str, str | None]] = [
        {"code": "no-evidence", "evidence": None, "by": "owner"},
        {"code": "no-evidence", "evidence": "", "by": "owner"},
        {"code": "no-closer", "evidence": "walk:2026-11-16", "by": None},
        {"code": "bad-evidence-kind", "evidence": "hunch:yes", "by": "owner"},
        {"code": "unknown-actor", "evidence": "walk:2026-11-16", "by": "stranger"},
    ]
    refused_ok = 0
    for case in bad_closes:
        refused(str(case["code"]), store.close, "FX-001", evidence=case["evidence"], by=case["by"])
        refused_ok += 1
    assert (store.folder / FX_LIST).read_bytes() == before  # nothing written by any refusal
    done = store.close("FX-001", evidence='mail:"letter sent"', by="owner")
    assert done.task.status == "x" and done.task.done == "2026-11-16"
    text = list_text(store.folder)
    assert '@evidence:mail:"letter sent"' in line_of(text, "FX-001")
    assert "@by:owner" in line_of(text, "FX-001")
    assert text.index("🆔 FX-001") > text.index("## Closed")
    report("T-KH-19 closes without evidence or closer refused", Rate(refused_ok, len(bad_closes)))
    report("T-KH-19 evidenced close succeeds", Rate(1, 1))


def test_the_planted_close_with_no_evidence_is_reported_not_repaired(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    (found,) = [f for f in store.lint() if f.code == "closed-no-evidence"]
    assert found.task_id == plant("P1")["task"]
    # an unrelated write is still allowed: only a write that adds a new error is refused
    store.close("FX-001", evidence="walk:2026-11-16", by="owner")
    assert [f.task_id for f in store.lint() if f.code == "closed-no-evidence"] == ["FX-014"]


def test_a_closed_task_is_not_closed_twice_and_a_missing_one_is_named(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    refused("not-open", store.close, "FX-013", evidence="walk:2026-11-16", by="owner")
    refused("not-found", store.close, "FX-999", evidence="walk:2026-11-16", by="owner")


def test_any_actor_may_close_but_only_the_owner_edits(tmp_path: Path) -> None:
    store = make_store(tmp_path, actor="agent", actors=("owner", "harness", "agent"))
    store.close("FX-001", evidence='file:"notes/letter.md"', by="agent")
    for op, kw in (
        (store.add, dict(prefix="FX", action="Read it", src="talk:2026-11-16", due="2026-12-01")),
        (store.revise, dict(task_id="FX-003", due="2026-12-01")),
        (store.cancel, dict(task_id="FX-003", evidence='said:"no"', by="agent")),
        (store.reopen, dict(task_id="FX-016")),
    ):
        refused("owner-only", op, **kw)
    report("T-KH-19 owner-only edits refused", Rate(4, 4))


# -- adding ---------------------------------------------------------------------------------


def test_add_takes_the_next_id_today_as_created_and_the_canonical_place(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    task = store.add(
        "FX", "Read the finding aid", src='file:"notes/fa.md"', due="2026-11-17", priority="high"
    )
    # the write began with a reconcile, which gave the overdue gate its follow-up: FX-017
    assert store.task("FX-017").field("src") == "gate:FX-G001"
    assert task.id == "FX-018" and task.created == "2026-11-16" and task.status == " "
    text = list_text(store.folder)
    opens = [ln for ln in text.splitlines() if ln.startswith("- [") and "🆔 FX-0" in ln]
    assert "FX-018" in opens[0]  # due 11-17 sorts first
    refused("no-such-list", store.add, "ZZ", "Read it", src="talk:2026-11-16", undated=True)


def test_an_open_task_needs_a_due_date_or_an_explicit_undated(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    refused("would-add-lint-error", store.add, "FX", "Read it", src="talk:2026-11-16")
    refused(
        "would-add-lint-error",
        store.add,
        "FX",
        "Read it",
        src="talk:2026-11-16",
        due="2026-12-01",
        undated=True,
    )
    refused(
        "would-add-lint-error", store.add, "FX", "Read it", src="talk:2026-11-16", due="2026-13-01"
    )
    ok = store.add("FX", "Read it", src="talk:2026-11-16", undated=True)
    assert ok.field("undated") == ""  # present, no value
    assert "@undated" in line_of(list_text(store.folder), ok.id)


def test_one_task_per_source_except_the_shared_kinds(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    refused(
        "duplicate-source",
        store.add,
        "FX",
        "Reply to the registrar",
        src="mail:2026-11-05",
        due="2026-12-01",
    )
    refused(
        "duplicate-source",
        store.add,
        "FX",
        "Reply to the registrar",
        src="mail:2026-11-05",
        due="2026-12-01",
        force=True,
    )
    # a source that only a closed task carries is taken too
    refused(
        "duplicate-source",
        store.add,
        "FX",
        "Reply to the registrar",
        src="mail:2026-10-14",
        due="2026-12-01",
    )
    # the two kinds that stand for the owner's own say-so may repeat
    store.add("FX", "Ring the registrar", src="talk:2026-11-09", due="2026-12-01")
    store.add("FX", "Ring the library", src="legacy:2026-10", due="2026-12-01")
    kinds = make_store(tmp_path, shared_src_kinds=("talk", "legacy", "note"))
    kinds.add("FX", "Check the shelves", src="note:one", due="2026-12-01")
    kinds.add("FX", "Check the basement", src="note:one", due="2026-12-01")


def test_a_near_duplicate_is_refused_unless_forced(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    err = refused(
        "near-duplicate",
        store.add,
        "FX",
        "Email the archivist about the opening hours of the reading room",
        src="mail:2026-11-16",
        due="2026-12-01",
    )
    assert "FX-004" in str(err) and "FX-005" in str(err)
    store.add(
        "FX",
        "Email the archivist about the opening hours of the reading room",
        src="mail:2026-11-16",
        due="2026-12-01",
        force=True,
    )
    # below the threshold is allowed
    store.add(
        "FX",
        "Email the archivist about a microfilm reader",
        src="mail:2026-11-17",
        due="2026-12-01",
    )


def test_a_gate_needs_a_holder_and_a_task_it_blocks(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    gate_args = dict(src="mail:2026-11-16", gate=True, followup="2026-12-01")
    refused(
        "would-add-lint-error",
        store.add,
        "FX",
        "Wait for the bursar",
        blocks=("FX-010",),
        **gate_args,
    )
    refused(
        "would-add-lint-error",
        store.add,
        "FX",
        "Wait for the bursar",
        holder="ext:bursar",
        **gate_args,
    )
    gate = store.add(
        "FX", "Wait for the bursar", holder="ext:bursar", blocks=("FX-010",), **gate_args
    )
    assert (
        gate.id == "FX-G003"
        and gate.followup == "2026-12-01"
        and gate.field("holder") == "ext:bursar"
    )
    text = list_text(store.folder)
    assert text.index("🆔 FX-G003") < text.index("## Closed")
    assert text.index("🆔 FX-G003") > text.index("## Gates")
    assert store.task("FX-010").deps == ["FX-G003"]
    assert [f for f in store.lint() if f.task_id == "FX-G003" and f.level == "error"] == []


def test_ids_are_never_reused_after_a_line_is_deleted(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()  # the baseline, and the follow-up the overdue gate gets: FX-017
    first = store.add("FX", "Read the finding aid", src="talk:2026-11-16", undated=True)
    assert first.id == "FX-018"
    hand_edit(store.folder, line_of(list_text(store.folder), "FX-018") + "\n", "")
    result = store.reconcile()
    assert result.deleted == ["FX-018"]
    assert store.add("FX", "Read the index", src="talk:2026-11-17", undated=True).id == "FX-019"


# -- cascades, cancel, reopen, revise -------------------------------------------------------


def test_closing_a_task_closes_the_gate_only_it_waited_on(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    done = store.close("FX-002", evidence="walk:2026-11-16", by="owner")
    assert done.cascaded == ["FX-G001"]
    gate = store.task("FX-G001")
    assert gate.status == "x"
    assert gate.field("evidence") == "cascade:FX-002" and gate.field("by") == "harness"
    assert store.task("FX-G002").status == " "


def test_a_gate_another_open_task_waits_on_is_not_closed(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.add(
        "FX",
        "Read the reading room rules",
        src="talk:2026-11-16",
        due="2026-12-01",
        deps=("FX-G001",),
    )
    done = store.close("FX-002", evidence="walk:2026-11-16", by="owner")
    assert done.cascaded == []
    assert store.task("FX-G001").status == " "


def test_closing_over_an_open_prerequisite_says_so(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    done = store.close("FX-009", evidence="walk:2026-11-16", by="owner")
    assert any("FX-007" in n for n in done.notes)


def test_cancel_needs_evidence_and_a_closer_and_reopen_clears_them(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    refused("no-evidence", store.cancel, "FX-003", evidence=None, by="owner")
    refused("no-closer", store.cancel, "FX-003", evidence='said:"no"', by=None)
    store.cancel("FX-003", evidence='said:"talk dropped"', by="owner")
    line = line_of(list_text(store.folder), "FX-003")
    assert "[-]" in line and "❌ 2026-11-16" in line and "@by:owner" in line
    store.reopen("FX-003")
    line = line_of(list_text(store.folder), "FX-003")
    assert "[ ]" in line and "❌" not in line and "@evidence" not in line and "@by" not in line
    refused("not-closed", store.reopen, "FX-003")


def test_revise_changes_fields_and_refuses_a_new_lint_error(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.revise("FX-003", due="2026-11-25", priority="highest")
    line = line_of(list_text(store.folder), "FX-003")
    assert "📅 2026-11-25" in line and "🔺" in line
    before = (store.folder / FX_LIST).read_bytes()
    refused("would-add-lint-error", store.revise, "FX-003", due="2026-02-31")
    refused("would-add-lint-error", store.revise, "FX-003", fields={"frob": "x"})
    assert (store.folder / FX_LIST).read_bytes() == before


# -- history, lock, atomic writes -----------------------------------------------------------


def test_every_write_is_appended_to_the_history(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    assert store.history_lines() == []
    store.close("FX-001", evidence="walk:2026-11-16", by="owner")
    first = store.history_lines()
    assert len(first) >= 1 and any(
        "FX-001" in ln and "close" in ln and "owner" in ln for ln in first
    )
    store.revise("FX-003", due="2026-11-25")
    second = store.history_lines()
    assert second[: len(first)] == first and len(second) > len(first)
    assert (store.folder / "TODO_HISTORY.md").exists()
    refused("no-evidence", store.close, "FX-006", evidence=None, by="owner")
    assert store.history_lines() == second  # a refusal writes nothing


def test_a_second_writer_is_turned_away_while_the_lock_is_held(tmp_path: Path) -> None:
    store = make_store(tmp_path, lock_timeout=0.1)
    before = (store.folder / FX_LIST).read_bytes()
    with FileLock(store.folder / ".todo.lock", timeout=1.0):
        with pytest.raises(TodoBusy):
            store.close("FX-001", evidence="walk:2026-11-16", by="owner")
        assert store.lint() is not None  # reads go on
    assert (store.folder / FX_LIST).read_bytes() == before
    store.close("FX-001", evidence="walk:2026-11-16", by="owner")  # released: it works


def test_a_failed_write_leaves_the_old_file_and_no_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = make_store(tmp_path)
    before = (store.folder / FX_LIST).read_bytes()

    def boom(src: str, dst: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        store.close("FX-001", evidence="walk:2026-11-16", by="owner")
    monkeypatch.undo()
    assert (store.folder / FX_LIST).read_bytes() == before
    assert sorted(p.name for p in store.folder.iterdir() if p.suffix == ".tmp") == []
    assert store.history_lines() == []  # the history is not written for a write that failed


def test_the_replace_is_retried_when_the_file_is_briefly_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = make_store(tmp_path)
    real, calls = os.replace, {"n": 0}

    def flaky(src: str, dst: str) -> None:
        calls["n"] += 1
        if calls["n"] <= 3:
            raise PermissionError("in use")
        real(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    store.close("FX-001", evidence="walk:2026-11-16", by="owner")
    monkeypatch.undo()
    assert calls["n"] >= 4
    assert store.task("FX-001").status == "x"


def test_a_legacy_list_is_never_parsed_or_written(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    legacy = store.folder / "OLD.md"
    legacy.write_bytes(b"---\ntags: [todo]\n---\n# To Do\n\n- [ ] Old thing\n")
    before = legacy.read_bytes()
    store.close("FX-001", evidence="walk:2026-11-16", by="owner")
    store.reconcile()
    assert legacy.read_bytes() == before
    assert [p.name for p in store.legacy_files()] == ["OLD.md"]


# -- reconcile: the owner ticks ---------------------------------------------------------


def test_a_hand_tick_becomes_a_recorded_close(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()  # the baseline
    hand_edit(store.folder, "- [ ] Draft the letter of intent", "- [x] Draft the letter of intent")
    result = store.reconcile()
    assert result.ticked == ["FX-001"]
    line = line_of(list_text(store.folder), "FX-001")
    assert "@evidence:tick" in line and "@by:owner" in line and "✅ 2026-11-16" in line
    assert list_text(store.folder).index("🆔 FX-001") > list_text(store.folder).index("## Closed")
    assert any("FX-001" in ln and "tick" in ln for ln in store.history_lines())


def test_an_untick_reopens_and_a_hand_added_box_is_adopted(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    hand_edit(
        store.folder,
        "- [x] Read the call for the archives fellowship",
        "- [ ] Read the call for the archives fellowship",
    )
    hand_edit(store.folder, "## Open\n\n", "## Open\n\n- [ ] Buy stamps\n")
    result = store.reconcile()
    assert result.unticked == ["FX-016"]
    (adopted,) = result.adopted
    task = store.task(adopted)
    assert task.action == "Buy stamps" and task.field("src") == "owner:2026-11-16"
    assert task.created == "2026-11-16" and task.field("undated") == ""
    assert "@evidence" not in line_of(list_text(store.folder), "FX-016")
    assert [f for f in store.lint() if f.level == "error" and f.task_id == adopted] == []


def test_prose_in_a_section_is_moved_to_the_history(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    hand_edit(store.folder, "## Gates\n\n", "## Gates\n\nRemember to ask Sam about the key\n\n")
    result = store.reconcile()
    assert result.prose == 1
    assert "Remember to ask Sam" not in list_text(store.folder)
    assert any("Remember to ask Sam" in ln for ln in store.history_lines())


def test_every_write_begins_by_recording_a_hand_tick(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    hand_edit(store.folder, "- [ ] Draft the letter of intent", "- [x] Draft the letter of intent")
    store.revise("FX-003", due="2026-11-25")
    assert "@evidence:tick" in line_of(list_text(store.folder), "FX-001")


# -- reconcile: follow-ups for an overdue third-party gate (plant P3) -------------------------


def test_an_overdue_third_party_gate_gets_one_follow_up_task(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    expected = plant("P3")["expected_followup"]
    result = store.reconcile()
    assert len(result.followups) == 1
    task = store.task(result.followups[0])
    assert task.due == expected["due"] == "2026-11-18"
    assert expected["tag"] in task.tags
    assert task.field("src") == expected["src"] == "gate:FX-G001"
    assert task.status == " " and task.created == "2026-11-16" and task.field("undated") is None
    assert [f for f in store.lint() if f.level == "error" and f.task_id == task.id] == []
    assert store.reconcile().followups == []  # once, not on every pass
    refused(
        "duplicate-source", store.add, "FX", "Chase again", src="gate:FX-G001", due="2026-12-01"
    )
    report("T-KH-19 overdue gate follow-up created", Rate(1, 1))


def test_a_gate_that_is_not_overdue_gets_none(tmp_path: Path) -> None:
    store = make_store(tmp_path, clock=FixedClock(NOON.replace(day=9)))
    assert store.reconcile().followups == []  # follow-up date 2026-11-09 is not past on the 9th
    assert TODAY.day == 16


def test_a_list_that_cannot_be_read_is_not_mistaken_for_deleted_lines(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    path = store.folder / FX_LIST
    good = path.read_bytes()
    path.write_bytes(b"\xff\xfe not utf-8")
    result = store.reconcile()
    assert result.deleted == []
    path.write_bytes(good)
    assert store.reconcile().deleted == []  # nothing was retired: its ids are still its own


def test_a_box_added_by_hand_already_ticked_is_adopted_as_a_recorded_close(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.reconcile()
    hand_edit(store.folder, "## Closed\n\n", "## Closed\n\n- [x] Posted the form\n")
    (adopted,) = store.reconcile().adopted
    line = line_of(list_text(store.folder), adopted)
    assert "[x]" in line and "@evidence:tick" in line and "@by:owner" in line
    assert "✅ 2026-11-16" in line and "@src:owner:2026-11-16" in line
    assert [f for f in store.lint() if f.task_id == adopted and f.level == "error"] == []
