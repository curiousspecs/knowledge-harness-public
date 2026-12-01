"""T-KH-19 / KH-63: the lint the owner's existing tool enforces in code, run on `todo-01` and on
small lists with one fault each. A clean list is quiet; every fault is named with its task."""

from __future__ import annotations

from datetime import date

import pytest
from helpers import report
from helpers_todos import FX_LIST, TODAY, original_bytes
from todo_truth import clean, lint_errors_expected

from knowledgeharness.scoring import Rate
from knowledgeharness.todos.evidence import EVIDENCE_KINDS, evidence_problem
from knowledgeharness.todos.lint import Finding, lint_list
from knowledgeharness.todos.listfile import ListFile

HEAD = "---\ntags: [todo]\norgan: x\nprefix: AB\n---\n# To Do — X\n\nRules: [[SPEC]]. Written only by the to-do tool; the owner ticks.\n\n"
OK_OPEN = "- [ ] Read the call @src:talk:2026-11-01 🆔 AB-001 🔼 ➕ 2026-11-01 📅 2026-12-01"


def mk(open_: list[str] | None = None, gates: list[str] | None = None, closed: list[str] | None = None,
       extra: str = "", head: str = HEAD) -> ListFile:  # fmt: skip
    def block(name: str, lines: list[str] | None) -> str:
        return f"## {name}\n\n" + "".join(f"{ln}\n" for ln in lines or []) + ("\n" if lines else "")

    text = head + block("Open", open_) + block("Gates", gates) + block("Closed", closed) + extra
    return ListFile.parse(text.rstrip("\n") + "\n", "AB.md")


def codes(found: list[Finding], level: str = "error") -> list[str]:
    return sorted(f.code for f in found if f.level == level)


def errors_of(lf: ListFile) -> list[str]:
    return codes(lint_list(lf, TODAY))


def test_the_clean_list_has_no_errors() -> None:
    assert errors_of(mk([OK_OPEN])) == []


# -- todo-01 ------------------------------------------------------------------------------


def test_todo_01_has_exactly_the_planted_lint_errors(tmp_path) -> None:  # type: ignore[no-untyped-def]
    found = lint_list(ListFile.parse(original_bytes(tmp_path).decode("utf-8"), FX_LIST), TODAY)
    errors = [f for f in found if f.level == "error"]
    expected = lint_errors_expected()
    assert len(errors) == len(expected) == 2
    by_task = {(f.task_id, f.code) for f in errors}
    assert by_task == {("FX-014", "closed-no-evidence"), ("FX-014", "closed-no-closer")}
    caught = sum(
        1 for task, msg in expected if any(f.task_id == task and msg in f.message for f in errors)
    )
    report("T-KH-19 todo-01 planted close reported", Rate(caught, len(expected)))
    assert caught == len(expected)


def test_todo_01_clean_negatives_stay_quiet(tmp_path) -> None:  # type: ignore[no-untyped-def]
    found = lint_list(ListFile.parse(original_bytes(tmp_path).decode("utf-8"), FX_LIST), TODAY)
    errored = {f.task_id for f in found if f.level == "error"}
    quiet = (
        set(clean("closed_with_evidence"))
        | set(clean("explicit_undated"))
        | set(clean("gate_not_overdue"))
    )
    assert errored.isdisjoint(quiet)
    undated = [f for f in found if f.task_id == "FX-008"]
    assert [f.level for f in undated] == ["warning"] and undated[0].code == "undated"
    report("T-KH-19 clean todo-01 tasks quiet", Rate(len(quiet) - len(errored & quiet), len(quiet)))


# -- one fault each -----------------------------------------------------------------------

CASES: list[tuple[str, str, ListFile]] = [
    ("no-id", "no-id", mk(["- [ ] Read the call @src:talk:2026-11-01 ➕ 2026-11-01 📅 2026-12-01"])),
    ("bad-id", "bad-id", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 AB-1 ➕ 2026-11-01 📅 2026-12-01"])),
    ("prefix-mismatch", "prefix-mismatch", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 ZZ-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("duplicate-id", "duplicate-id", mk([OK_OPEN, OK_OPEN.replace("Read the call", "Read the other call")])),
    ("wrong-section", "wrong-section", mk(closed=[OK_OPEN])),
    ("wrong-section-gate", "wrong-section", mk(["- [ ] Wait for them @src:talk:2026-11-01 @holder:ext:x 🆔 AB-G001 ➕ 2026-11-01 ⏳ 2026-12-01"])),
    ("no-created", "no-created", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 AB-001 📅 2026-12-01"])),
    ("no-src", "no-src", mk(["- [ ] Read the call 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("unknown-field", "unknown-field", mk(["- [ ] Read the call @src:talk:2026-11-01 @frob:x 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("unbalanced-quote", "unbalanced-quote", mk(['- [ ] Read the call @src:file:"a b.md 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01'])),
    ("hash-in-action", "hash-in-action", mk(["- [ ] Read the call #oops now @src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("gate-no-holder", "gate-no-holder", mk(gates=["- [ ] Wait for them @src:talk:2026-11-01 🆔 AB-G001 ➕ 2026-11-01 ⏳ 2026-12-01", "- [ ] Do it @src:talk:2026-11-02 🆔 AB-002 ⛔ AB-G001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("no-due", "no-due", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01"])),
    ("undated-with-due", "undated-with-due", mk(["- [ ] Read the call @src:talk:2026-11-01 @undated 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("no-done-date", "no-done-date", mk(closed=['- [x] Read the call @src:talk:2026-11-01 @evidence:walk:2026-11-02 @by:owner 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01'])),
    ("no-cancelled-date", "no-cancelled-date", mk(closed=['- [-] Read the call @src:talk:2026-11-01 @evidence:walk:2026-11-02 @by:owner 🆔 AB-001 ➕ 2026-11-01'])),
    ("closed-no-evidence", "closed-no-evidence", mk(closed=["- [x] Read the call @src:talk:2026-11-01 @by:owner 🆔 AB-001 ➕ 2026-11-01 ✅ 2026-11-02"])),
    ("closed-no-closer", "closed-no-closer", mk(closed=["- [x] Read the call @src:talk:2026-11-01 @evidence:walk:2026-11-02 🆔 AB-001 ➕ 2026-11-01 ✅ 2026-11-02"])),
    ("bad-evidence-kind", "bad-evidence-kind", mk(closed=["- [x] Read the call @src:talk:2026-11-01 @evidence:hunch:yes @by:owner 🆔 AB-001 ➕ 2026-11-01 ✅ 2026-11-02"])),
    ("bad-date", "bad-date", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01 📅 2026-13-45"])),
    ("missing-prereq", "missing-prereq", mk(["- [ ] Read the call @src:talk:2026-11-01 🆔 AB-001 ⛔ AB-009 ➕ 2026-11-01 📅 2026-12-01"])),
    ("orphan-gate", "orphan-gate", mk(gates=["- [ ] Wait for them @src:talk:2026-11-01 @holder:ext:x 🆔 AB-G001 ➕ 2026-11-01 ⏳ 2026-12-01"])),
    ("dependency-cycle", "dependency-cycle", mk([
        "- [ ] Read one @src:talk:2026-11-01 🆔 AB-001 ⛔ AB-002 ➕ 2026-11-01 📅 2026-12-01",
        "- [ ] Read two @src:talk:2026-11-02 🆔 AB-002 ⛔ AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("prose-line", "prose-line", mk([OK_OPEN, "Some stray prose in the section"])),
    ("unknown-section", "unknown-section", mk([OK_OPEN], extra="\n## Later\n\n- [ ] Read it @src:talk:2026-11-01 🆔 AB-002 ➕ 2026-11-01 📅 2026-12-01\n")),
    ("bad-status", "bad-status", mk(["- [?] Read the call @src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("empty-action", "empty-action", mk(["- [ ] @src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
    ("action-too-long", "action-too-long", mk(["- [ ] Read " + "word " * 40 + "@src:talk:2026-11-01 🆔 AB-001 ➕ 2026-11-01 📅 2026-12-01"])),
]  # fmt: skip


@pytest.mark.parametrize(("name", "code", "lf"), CASES, ids=[c[0] for c in CASES])
def test_each_fault_is_reported_with_its_code(name: str, code: str, lf: ListFile) -> None:
    found = lint_list(lf, TODAY)
    assert code in codes(found), [(f.code, f.task_id) for f in found]


def test_each_planted_fault_is_reported_as_a_count() -> None:
    hit = sum(1 for _n, code, lf in CASES if code in errors_of(lf))
    report("T-KH-19 lint fault cases reported", Rate(hit, len(CASES)))
    assert hit == len(CASES)


def test_a_fault_names_its_task() -> None:
    lf = mk(
        closed=[
            "- [x] Read the call @src:talk:2026-11-01 @by:owner 🆔 AB-001 ➕ 2026-11-01 ✅ 2026-11-02"
        ]
    )
    (finding,) = [f for f in lint_list(lf, TODAY) if f.code == "closed-no-evidence"]
    assert finding.task_id == "AB-001" and finding.line > 0


def test_warnings_are_not_errors() -> None:
    lf = mk(
        [
            "- [ ] Zonk the call @src:talk:2026-11-01 @undated #weird 🆔 AB-001 ➕ 2026-11-01",
            "- [ ] Read " + "word " * 22 + "@src:odd:thing 🆔 AB-002 ➕ 2026-11-01 📅 2026-12-01",
            "- [ ] Do it @src:talk:2026-11-02 🆔 AB-003 ⛔ AB-G001 ➕ 2026-11-01 📅 2026-12-01",
        ],
        gates=[
            "- [ ] Wait for them @src:talk:2026-11-01 @holder:ext:x 🆔 AB-G001 ➕ 2026-11-01",
        ],
    )
    found = lint_list(lf, TODAY)
    assert codes(found) == []
    assert set(codes(found, "warning")) == {
        "undated",
        "unknown-verb",
        "unknown-tag",
        "long-action",
        "unknown-src-kind",
        "gate-no-followup",
    }


def test_an_open_task_with_an_explicit_undated_is_not_an_error() -> None:
    lf = mk(["- [ ] Read the call @src:talk:2026-11-01 @undated 🆔 AB-001 ➕ 2026-11-01"])
    assert errors_of(lf) == []


# -- evidence kinds ----------------------------------------------------------------------


def test_evidence_kinds_are_checked_against_a_list() -> None:
    assert set(EVIDENCE_KINDS) >= {"said", "walk", "file", "mail", "cal", "tick", "cascade"}
    for good in (
        'said:"owner decided"',
        "walk:2026-10-20",
        'file:"a/b.md"',
        "mail:abc",
        "cal:evt1",
    ):
        assert evidence_problem(good) is None, good
    assert evidence_problem("tick") is None
    assert evidence_problem(None) is not None
    assert evidence_problem("") is not None
    assert "hunch" in (evidence_problem("hunch:yes") or "")
    assert evidence_problem("said:") is not None  # a kind with nothing behind it
    assert evidence_problem("said") is not None


def test_a_date_helper_is_not_confused_by_the_reference_date() -> None:
    assert date(2026, 11, 16) == TODAY
