"""The lint the owner's existing tool enforces in code (docs/21 section 3.17).

Each rule family is a module-level function that returns findings, so the T-KH-44 check can
switch one off and the suite must then fail. A finding is an error (blocking) or a warning.
`lint_list` is what everything calls; a write that would add a new error is refused.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from knowledgeharness.projects.recurrence import RecurrenceError, parse_rule
from knowledgeharness.todos import evidence
from knowledgeharness.todos.grammar import (
    CLOSED_STATUSES,
    DEFAULT_SRC_KINDS,
    DEFAULT_TAGS,
    KNOWN_FIELDS,
    OPEN_STATUSES,
    STATUSES,
    VERBS,
    Task,
    split_id,
    valid_date,
)
from knowledgeharness.todos.listfile import ListFile

ERROR, WARNING = "error", "warning"
MAX_ACTION, WARN_ACTION = 160, 100


@dataclass(frozen=True)
class Finding:
    level: str
    code: str
    task_id: str | None
    message: str
    line: int = 0

    def describe(self) -> str:
        where = f" line {self.line}" if self.line else ""
        return f"{self.task_id or '-'} {self.level} {self.code}{where}: {self.message}"


def _err(code: str, task: Task, message: str) -> Finding:
    return Finding(ERROR, code, task.id or None, message, task.line_no)


def _warn(code: str, task: Task, message: str) -> Finding:
    return Finding(WARNING, code, task.id or None, message, task.line_no)


# -- structure ------------------------------------------------------------------------------


def structure_problems(lf: ListFile) -> list[Finding]:
    out: list[Finding] = []
    seen: dict[str, Task] = {}
    for t in lf.tasks:
        for problem in t.problems:
            code, _, text = problem.partition(": ")
            out.append(_err(code, t, text))
        if not t.id:
            if not any(p.startswith("no-id") for p in t.problems):
                out.append(_err("no-id", t, "the line has no 🆔 id"))
            continue
        parts = split_id(t.id)
        if parts is None:
            out.append(_err("bad-id", t, f"{t.id!r} is not PREFIX-nnn or PREFIX-Gnnn"))
        elif parts[0] != lf.prefix:
            out.append(
                _err("prefix-mismatch", t, f"{t.id} does not carry the list's prefix {lf.prefix}")
            )
        if t.id in seen:
            out.append(_err("duplicate-id", t, f"{t.id} is also on line {seen[t.id].line_no}"))
        seen[t.id] = t
        if t.where in lf.other_sections:
            continue
        if t.status in STATUSES and t.where != t.section:
            out.append(
                _err(
                    "wrong-section",
                    t,
                    f"{t.id} is under {t.where!r}, a {t.section} task belongs in {t.section!r}",
                )
            )
    for header in lf.other_sections:
        out.append(Finding(ERROR, "unknown-section", None, f"unknown section {header!r}"))
    for p in lf.prose:
        out.append(Finding(ERROR, "prose-line", None, f"prose in the list: {p.text!r}", p.line_no))
    return out


# -- fields ---------------------------------------------------------------------------------


def field_problems(lf: ListFile, today: date) -> list[Finding]:
    out: list[Finding] = []
    for t in lf.tasks:
        if not t.action:
            out.append(_err("empty-action", t, "the action is empty"))
        if len(t.action) > MAX_ACTION:
            out.append(
                _err(
                    "action-too-long",
                    t,
                    f"the action is {len(t.action)} characters, over {MAX_ACTION}",
                )
            )
        if any(w.startswith("#") for w in t.action.split()):
            out.append(_err("hash-in-action", t, "a #tag sits inside the action text"))
        if not t.created:
            out.append(_err("no-created", t, "no ➕ created date"))
        if t.field("src") is None:
            out.append(_err("no-src", t, "no @src"))
        for key, _v in t.fields:
            if key not in KNOWN_FIELDS:
                out.append(_err("unknown-field", t, f"@{key} is not a field of the line grammar"))
        out += _date_problems(t)
        if t.is_gate and t.is_open and t.field("holder") is None:
            out.append(_err("gate-no-holder", t, "a gate needs an @holder"))
        out += _recurrence_problems(t)
    return out


def _date_problems(t: Task) -> list[Finding]:
    names = ("created", "start", "followup", "due", "done", "cancelled")
    return [
        _err("bad-date", t, f"{n} date {getattr(t, n)!r} is not a calendar date (YYYY-MM-DD)")
        for n in names
        if getattr(t, n) is not None and not valid_date(getattr(t, n))
    ]


def _recurrence_problems(t: Task) -> list[Finding]:
    if t.recur is None:
        return []
    try:
        rule = parse_rule(t.recur)
    except RecurrenceError as exc:
        return [_err("bad-recurrence", t, str(exc))]
    if rule is None:
        return [_err("bad-recurrence", t, "🔁 has no rule after it")]
    if not t.due or not valid_date(t.due):
        return [_err("recur-no-due", t, "a recurring task needs a due date")]
    weekday = date.fromisoformat(t.due).weekday()
    if weekday != rule.weekday:
        return [_err("recur-weekday", t, f"due {t.due} is not a {rule.weekday_name}")]
    return []


def due_problems(lf: ListFile) -> list[Finding]:
    out: list[Finding] = []
    for t in lf.tasks:
        undated = t.field("undated") is not None
        if t.is_open and not t.is_gate and t.status in OPEN_STATUSES and not t.due and not undated:
            out.append(_err("no-due", t, "an open task needs a due date or an explicit @undated"))
        if undated and t.due:
            out.append(_err("undated-with-due", t, "@undated on a task that has a due date"))
    return out


# -- closing --------------------------------------------------------------------------------


def closed_problems(lf: ListFile) -> list[Finding]:
    out: list[Finding] = []
    for t in lf.tasks:
        if t.status not in CLOSED_STATUSES:
            continue
        if t.status == "x" and not t.done:
            out.append(_err("no-done-date", t, "done without a ✅ date"))
        if t.status == "-" and not t.cancelled:
            out.append(_err("no-cancelled-date", t, "cancelled without a ❌ date"))
        ev = t.field("evidence")
        if ev is None or not ev.strip():
            out.append(_err("closed-no-evidence", t, "closed without @evidence"))
        else:
            bad = evidence.evidence_problem(ev)
            if bad:
                out.append(_err("bad-evidence-kind", t, bad))
        if not (t.field("by") or "").strip():
            out.append(_err("closed-no-closer", t, "closed without @by"))
    return out


# -- dependencies ---------------------------------------------------------------------------


def dependency_problems(lf: ListFile) -> list[Finding]:
    out: list[Finding] = []
    ids = {t.id for t in lf.tasks}
    for t in lf.tasks:
        for dep in t.deps:
            parts = split_id(dep)
            if (parts is None or parts[0] == lf.prefix) and dep not in ids:
                out.append(_err("missing-prereq", t, f"prerequisite {dep} is not in the list"))
    out += _cycles(lf)
    return out


def _cycles(lf: ListFile) -> list[Finding]:
    graph = {t.id: [d for d in t.deps if d] for t in lf.tasks if t.id}
    by_id = lf.by_id()
    out: list[Finding] = []
    state: dict[str, int] = {}

    def visit(node: str, path: list[str]) -> None:
        state[node] = 1
        for nxt in graph.get(node, []):
            if nxt not in graph:
                continue
            if state.get(nxt) == 1:
                cycle = [*path[path.index(nxt) :], nxt] if nxt in path else [node, nxt]
                out.append(_err("dependency-cycle", by_id[node], "cycle: " + " -> ".join(cycle)))
            elif state.get(nxt) is None:
                visit(nxt, [*path, nxt])
        state[node] = 2

    for node in graph:
        if state.get(node) is None:
            visit(node, [node])
    return out


def orphan_gate_problems(lf: ListFile) -> list[Finding]:
    """An open gate that no open task waits on."""
    waited = {d for t in lf.tasks if t.is_open for d in t.deps}
    return [
        _err("orphan-gate", t, f"gate {t.id} is not a prerequisite of any open task")
        for t in lf.tasks
        if t.is_gate and t.is_open and t.id not in waited
    ]


# -- warnings -------------------------------------------------------------------------------


def warnings_for(
    lf: ListFile, tags: Iterable[str] = DEFAULT_TAGS, src_kinds: Iterable[str] = DEFAULT_SRC_KINDS
) -> list[Finding]:
    known_tags, known_kinds = set(tags), set(src_kinds)
    out: list[Finding] = []
    for t in lf.tasks:
        if WARN_ACTION < len(t.action) <= MAX_ACTION:
            out.append(_warn("long-action", t, f"the action is {len(t.action)} characters"))
        first = t.action.split(" ", 1)[0].strip(".,;:").lower() if t.action else ""
        if first and not t.is_gate and first not in VERBS:
            out.append(_warn("unknown-verb", t, f"{first!r} is not a verb the list knows"))
        out += [
            _warn("unknown-tag", t, f"#{tag} is not a known tag")
            for tag in t.tags
            if tag not in known_tags
        ]
        src = t.field("src")
        if src and src.partition(":")[0] not in known_kinds:
            out.append(
                _warn(
                    "unknown-src-kind",
                    t,
                    f"@src kind {src.partition(':')[0]!r} is not a known kind",
                )
            )
        if t.field("undated") is not None:
            out.append(_warn("undated", t, "no date, on purpose"))
        holder = t.field("holder") or ""
        if t.is_gate and t.is_open and holder.startswith("ext:") and not t.followup:
            out.append(_warn("gate-no-followup", t, "a third-party gate has no ⏳ follow-up date"))
    return out


def lint_list(
    lf: ListFile,
    today: date | None = None,
    *,
    tags: Iterable[str] = DEFAULT_TAGS,
    src_kinds: Iterable[str] = DEFAULT_SRC_KINDS,
) -> list[Finding]:
    """Every finding for one list, errors first by line."""
    found = (
        structure_problems(lf)
        + field_problems(lf, today or date.today())
        + due_problems(lf)
        + closed_problems(lf)
        + dependency_problems(lf)
        + orphan_gate_problems(lf)
    )
    found.sort(key=lambda f: (f.line, f.code))
    return found + warnings_for(lf, tags, src_kinds)


def error_keys(findings: Sequence[Finding]) -> list[tuple[str | None, str, str]]:
    return [(f.task_id, f.code, f.message) for f in findings if f.level == ERROR]
