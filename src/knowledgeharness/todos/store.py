"""The to-do module's store: the writes, under a lock, atomically, with a history.

Every write follows one path (`_write`): take the lock, read every list, reconcile what the owner
did by hand (a tick, an untick, a new box, a deleted line, prose), apply the operation, and refuse
it if it adds a lint error that was not already there. Nothing is written until the whole
operation has succeeded, so a refusal writes nothing: not the list, not the history, not the
state file.

Rules the owner's existing tool enforces in code (docs/21 section 3.17) are here: evidence and a
closer to close, owner-only edits, one task per source, near-duplicate refusal, gate cascades and
follow-ups. Evidence kinds are checked against a list, and recurrence is added.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, tzinfo
from pathlib import Path
from typing import Any

from knowledgeharness.clock import Clock
from knowledgeharness.records.errors import LockTimeoutError
from knowledgeharness.records.locking import FileLock
from knowledgeharness.todos import evidence as evidence_kinds
from knowledgeharness.todos import recurrence
from knowledgeharness.todos import sweep as sweeps
from knowledgeharness.todos.grammar import (
    CLOSED_STATUSES,
    OPEN_STATUSES,
    PRIORITY_EMOJI,
    SHARED_SRC_KINDS,
    Task,
    split_id,
    valid_date,
)
from knowledgeharness.todos.lint import ERROR, Finding, lint_list
from knowledgeharness.todos.listfile import LegacyList, ListFile, ListFormatError
from knowledgeharness.todos.sweep import SweepFinding

HISTORY = "TODO_HISTORY.md"
STATE = ".todo_state.json"
LOCK = ".todo.lock"
OWNER_ACTORS = ("owner", "harness")  # the actors that may add, revise, cancel, reopen
_UNSET: Any = object()


class TodoRefused(Exception):
    """A write was refused and nothing was written. `code` names the rule."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


class TodoBusy(Exception):
    """Another writer holds the lock."""


@dataclass
class Closed:
    task: Task
    cascaded: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    next_occurrence: Task | None = None


@dataclass
class ReconcileResult:
    ticked: list[str] = field(default_factory=list)
    unticked: list[str] = field(default_factory=list)
    adopted: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    prose: int = 0
    followups: list[str] = field(default_factory=list)
    baseline: bool = False

    @property
    def changed(self) -> bool:
        return bool(
            self.ticked or self.unticked or self.adopted or self.deleted or self.prose
            or self.followups
        )  # fmt: skip


@dataclass
class SweepReport:
    findings: list[SweepFinding] = field(default_factory=list)
    lint: list[Finding] = field(default_factory=list)


# -- decisions (module-level so a detector switch can replace each) -------------------------


def owner_only_problem(actor: str) -> str | None:
    if actor not in OWNER_ACTORS:
        return f"{actor!r} may close a task with evidence; only {' or '.join(OWNER_ACTORS)} edit"
    return None


def source_problem(src: str | None, tasks: Sequence[Task], shared: Iterable[str]) -> str | None:
    """One task per source, except the kinds that stand for the owner's own say-so."""
    if not src or src.partition(":")[0] in set(shared):
        return None
    same = [t.id for t in tasks if t.field("src") == src]
    return f"@src:{src} already belongs to {', '.join(same)}" if same else None


def new_errors(before: Sequence[Finding], after: Sequence[Finding]) -> list[Finding]:
    """Errors in `after` that `before` did not have: one for one, by task and code."""
    pool: dict[tuple[str | None, str], int] = {}
    for f in before:
        if f.level == ERROR:
            pool[(f.task_id, f.code)] = pool.get((f.task_id, f.code), 0) + 1
    fresh: list[Finding] = []
    for f in after:
        if f.level != ERROR:
            continue
        key = (f.task_id, f.code)
        if pool.get(key, 0) > 0:
            pool[key] -= 1
        else:
            fresh.append(f)
    return fresh


def atomic_write(
    path: Path, data: bytes, *, retries: int = 6, sleep: Callable[[float], None] = time.sleep
) -> None:
    """Write to a temp file beside `path`, then replace it. A replace refused because the file is
    briefly in use is retried; any other failure leaves the old file and no temp file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    try:
        for attempt in range(retries + 1):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:
                if attempt == retries:
                    raise
                sleep(0.02 * (attempt + 1))
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


@dataclass
class _Session:
    """The lists as read for one write, in memory, and what has happened to them."""

    files: dict[str, tuple[Path, ListFile, str]]  # prefix -> path, parsed, original text
    state: dict[str, Any]
    history: list[str] = field(default_factory=list)
    changed: set[str] = field(default_factory=set)

    def tasks(self) -> list[Task]:
        return [t for _p, lf, _o in self.files.values() for t in lf.tasks]

    def find(self, task_id: str) -> tuple[ListFile, Task]:
        parts = split_id(task_id)
        lf = self.files.get(parts[0]) if parts else None
        if lf is not None:
            found = lf[1].by_id().get(task_id)
            if found is not None:
                return lf[1], found
        raise TodoRefused("not-found", f"no task {task_id}")


class TodoStore:
    def __init__(
        self,
        folder: Path | str,
        *,
        clock: Clock,
        actor: str = "owner",
        actors: Iterable[str] = OWNER_ACTORS,
        tz: tzinfo = UTC,
        shared_src_kinds: Iterable[str] = SHARED_SRC_KINDS,
        lock_timeout: float = 5.0,
    ) -> None:
        self.folder = Path(folder)
        self.clock, self.actor, self.tz = clock, actor, tz
        self.actors = tuple(dict.fromkeys([*OWNER_ACTORS, *actors, actor]))
        self.shared_src_kinds = tuple(shared_src_kinds)
        self.lock_timeout = lock_timeout

    # -- time -----------------------------------------------------------------------------

    def today(self) -> date:
        return self.clock.now().astimezone(self.tz).date()

    def _stamp(self) -> str:
        return self.clock.now().isoformat()

    # -- reading (no lock, no write) ------------------------------------------------------

    def _read_all(self) -> tuple[dict[str, tuple[Path, ListFile, str]], list[Path]]:
        files: dict[str, tuple[Path, ListFile, str]] = {}
        legacy: list[Path] = []
        if not self.folder.is_dir():
            return files, legacy
        for path in sorted(self.folder.glob("*.md")):
            if path.name == HISTORY:
                continue
            try:
                text = path.read_bytes().decode("utf-8")
                parsed = ListFile.parse(text, path.name)
            except LegacyList:
                legacy.append(path)
                continue
            except (ListFormatError, UnicodeDecodeError):
                continue
            files.setdefault(parsed.prefix, (path, parsed, text))
        return files, legacy

    def legacy_files(self) -> list[Path]:
        return self._read_all()[1]

    def lists(self) -> list[ListFile]:
        return [lf for _p, lf, _o in self._read_all()[0].values()]

    def tasks(self) -> list[Task]:
        return [t for lf in self.lists() for t in lf.tasks]

    def task(self, task_id: str) -> Task:
        for t in self.tasks():
            if t.id == task_id:
                return t
        raise TodoRefused("not-found", f"no task {task_id}")

    def lint(self) -> list[Finding]:
        today = self.today()
        return [f for lf in self.lists() for f in lint_list(lf, today)]

    def sweep(self) -> SweepReport:
        today = self.today()
        tasks = self.tasks()
        found = (
            sweeps.near_duplicates(tasks)
            + sweeps.duplicate_sources(tasks, self.shared_src_kinds)
            + sweeps.duplicate_cals(tasks)
            + sweeps.overdue_gates(tasks, today)
            + recurrence.skipped_dates(tasks, today)
        )
        return SweepReport(found, self.lint())

    def history_lines(self) -> list[str]:
        path = self.folder / HISTORY
        if not path.exists():
            return []
        return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.startswith("- ")]

    # -- the write path -------------------------------------------------------------------

    def _write(
        self, apply: Callable[[_Session], Any], result: ReconcileResult | None = None
    ) -> Any:
        self.folder.mkdir(parents=True, exist_ok=True)
        lock = FileLock(self.folder / LOCK, timeout=self.lock_timeout)
        try:
            lock.acquire()
        except LockTimeoutError as exc:
            raise TodoBusy(str(exc)) from exc
        try:
            files, _legacy = self._read_all()
            session = _Session(files, self._read_state())
            today = self.today()
            before = [f for _p, lf, _o in files.values() for f in lint_list(lf, today)]
            self._reconcile(session, today, result or ReconcileResult())
            outcome = apply(session)
            self._settle(session)
            after = [f for _p, lf, _o in session.files.values() for f in lint_list(lf, today)]
            fresh = new_errors(before, after)
            if fresh:
                raise TodoRefused(
                    "would-add-lint-error",
                    "; ".join(f"{f.task_id or '-'} {f.code}: {f.message}" for f in fresh),
                )
            self._commit(session)
            return outcome
        finally:
            lock.release()

    @staticmethod
    def _settle(session: _Session) -> None:
        """A task whose status changed now belongs in another section; the render puts it there."""
        for prefix in session.changed:
            for t in session.files[prefix][1].tasks:
                if t.where in ("open", "gates", "closed", ""):
                    t.where = t.section

    def _commit(self, session: _Session) -> None:
        for prefix in sorted(session.changed):
            path, lf, original = session.files[prefix]
            text = lf.render()
            if text != original:
                atomic_write(path, text.encode("utf-8"))
        self._save_state(session)
        if session.history:
            stamp = self._stamp()
            path = self.folder / HISTORY
            fresh = not path.exists()
            with open(path, "a", encoding="utf-8", newline="\n") as fh:
                if fresh:
                    fh.write("# To-do history\n\nEvery change to a list, appended by the tool.\n\n")
                for line in session.history:
                    fh.write(f"- {stamp} {line}\n")

    # -- state ----------------------------------------------------------------------------

    def _read_state(self) -> dict[str, Any]:
        path = self.folder / STATE
        if path.exists():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            return loaded if isinstance(loaded, dict) else {}
        return {}

    def _save_state(self, session: _Session) -> None:
        state = session.state
        last = {t.id: t.status for _p, lf, _o in session.files.values() for t in lf.tasks if t.id}
        state["last"] = last
        retired = set(state.get("retired", []))
        state["retired"] = sorted(retired)
        atomic_write(
            self.folder / STATE,
            (json.dumps(state, indent=1, sort_keys=True) + "\n").encode("utf-8"),
        )

    def snapshot(self) -> None:
        """Record the lists as they are, so a later hand edit is read against them."""

        def noop(_s: _Session) -> None:
            return None

        self._write(noop)

    # -- ids ------------------------------------------------------------------------------

    @staticmethod
    def _next_id(session: _Session, prefix: str, gate: bool) -> str:
        numbers: list[int] = []
        lf = session.files[prefix][1]
        for t in lf.tasks:
            parts = split_id(t.id)
            if parts and parts[0] == prefix and parts[1] == gate:
                numbers.append(parts[2])
        for rid in session.state.get("retired", []):
            parts = split_id(rid)
            if parts and parts[0] == prefix and parts[1] == gate:
                numbers.append(parts[2])
        return f"{prefix}-{'G' if gate else ''}{max(numbers, default=0) + 1:03d}"

    # -- history --------------------------------------------------------------------------

    def _log(self, session: _Session, verb: str, task_id: str, detail: str = "") -> None:
        tail = f" :: {detail}" if detail else ""
        session.history.append(f"{verb} {task_id} by {self.actor}{tail}")

    # -- reconcile: what the owner did by hand --------------------------------------------

    def reconcile(self) -> ReconcileResult:
        """Record what the owner did by hand, and make the follow-ups that are due."""
        result = ReconcileResult()
        self._write(lambda _s: None, result)
        return result

    def _reconcile(self, session: _Session, today: date, result: ReconcileResult) -> None:
        last: dict[str, str] | None = session.state.get("last")
        if last is None:
            result.baseline = True  # the first look: nothing to compare against
        for prefix, (_path, lf, _orig) in sorted(session.files.items()):
            self._reconcile_list(session, prefix, lf, last, today, result)
        present = {t.id for t in session.tasks()}
        for task_id in sorted(last or {}):
            parts = split_id(task_id)
            # an id counts as deleted only if its own list was read: an unreadable file is not a
            # file whose lines were all deleted
            if task_id in present or parts is None or parts[0] not in session.files:
                continue
            retired = set(session.state.get("retired", []))
            retired.add(task_id)
            session.state["retired"] = sorted(retired)
            result.deleted.append(task_id)
            session.history.append(f"deleted {task_id} by hand; the id is retired")
            session.changed.add(parts[0])
        self._followups(session, today, result)

    def _reconcile_list(
        self,
        session: _Session,
        prefix: str,
        lf: ListFile,
        last: dict[str, str] | None,
        today: date,
        result: ReconcileResult,
    ) -> None:
        iso = today.isoformat()
        for p in list(lf.prose):
            if p.section in ("open", "gates", "closed"):
                lf.prose.remove(p)
                result.prose += 1
                session.history.append(f"prose moved out of {prefix} {p.section}: {p.text.strip()}")
                session.changed.add(prefix)
        for t in list(lf.tasks):
            if not t.id and t.status in ("x", "-", " ", "/") and not t.problems:
                t.id = self._next_id(session, prefix, False)
                t.created = t.created or iso
                if t.field("src") is None:
                    t.fields.insert(0, ("src", f"owner:{iso}"))
                if t.is_closed:  # added already ticked: the tick is the record of the close
                    t.set_field("evidence", "tick")
                    t.set_field("by", "owner")
                    if t.status == "x":
                        t.done = t.done or iso
                    else:
                        t.cancelled = t.cancelled or iso
                elif not t.due and t.field("undated") is None:
                    t.fields.append(("undated", ""))
                result.adopted.append(t.id)
                session.history.append(f"adopted {t.id} (a box added by hand) :: {t.action}")
                session.changed.add(prefix)
                continue
            if last is None or t.id not in last:
                continue
            was_open, now_closed = last[t.id] in OPEN_STATUSES, t.status in CLOSED_STATUSES
            if was_open and now_closed and not (t.field("evidence") or "").strip():
                t.set_field("evidence", "tick")
                t.set_field("by", "owner")
                if t.status == "x":
                    t.done = t.done or iso
                else:
                    t.cancelled = t.cancelled or iso
                result.ticked.append(t.id)
                session.history.append(f"tick {t.id} by owner :: closed by hand, evidence tick")
                session.changed.add(prefix)
                self._after_close(session, lf, t, [], [])
            elif last[t.id] in CLOSED_STATUSES and t.status in OPEN_STATUSES:
                for key in ("evidence", "by"):
                    t.drop_field(key)
                t.done = t.cancelled = None
                result.unticked.append(t.id)
                session.history.append(f"untick {t.id} by owner :: reopened by hand")
                session.changed.add(prefix)

    def _followups(self, session: _Session, today: date, result: ReconcileResult) -> None:
        for finding in sweeps.overdue_gates(session.tasks(), today):
            gate_id = finding.task_ids[0]
            lf, gate = session.find(gate_id)
            task = Task(
                " ",
                f"Follow up with {finding.data['holder'][4:]} about {gate.id}",
                fields=[("src", f"gate:{gate.id}")],
                tags=["people"],
                id=self._next_id(session, lf.prefix, False),
                priority="medium",
                created=today.isoformat(),
                due=finding.data["followup_due"],
            )
            lf.tasks.append(task)
            task.where = task.section
            session.changed.add(lf.prefix)
            result.followups.append(task.id)
            session.history.append(
                f"followup {task.id} added for overdue gate {gate.id} :: due {task.due}"
            )

    # -- close effects: gate cascade and the next occurrence ------------------------------

    def _after_close(
        self,
        session: _Session,
        lf: ListFile,
        task: Task,
        cascaded: list[str],
        notes: list[str],
    ) -> Task | None:
        today = self.today()
        for dep in task.deps:
            gate = lf.by_id().get(dep)
            if gate is None:
                continue
            if gate.is_gate and gate.is_open:
                others = [t for t in lf.tasks if t.is_open and t.id != task.id and dep in t.deps]
                if not others:
                    gate.status = "x"
                    gate.done = today.isoformat()
                    gate.set_field("evidence", f"cascade:{task.id}")
                    gate.set_field("by", "harness")
                    cascaded.append(gate.id)
                    session.history.append(f"close {gate.id} by harness :: cascade from {task.id}")
            elif gate.is_open:
                notes.append(f"{task.id} was closed while its prerequisite {gate.id} is still open")
        return self._next_occurrence(session, lf, task, today)

    def _next_occurrence(
        self, session: _Session, lf: ListFile, task: Task, today: date
    ) -> Task | None:
        head = recurrence.head_of(task)
        rule = recurrence.rule_of(task)
        if head is None or rule is None or not task.due or not valid_date(task.due):
            return None
        members = [t for t in lf.tasks if recurrence.head_of(t) == head]
        anchor = recurrence.anchor_of(members)
        if anchor is None:
            return None
        when = recurrence.next_date(rule, anchor, date.fromisoformat(task.due), today)
        src = recurrence.occurrence_src(head, when)
        if any(t.field("src") == src for t in lf.tasks):
            return None
        skip = {"src", "evidence", "by", "checked", "cal", "undated"}
        made = Task(
            " ",
            task.action,
            fields=[("src", src), *[(k, v) for k, v in task.fields if k not in skip]],
            tags=list(task.tags),
            id=self._next_id(session, lf.prefix, False),
            priority=task.priority,
            recur=task.recur,
            created=today.isoformat(),
            due=when.isoformat(),
        )
        made.where = made.section
        lf.tasks.append(made)
        session.history.append(f"add {made.id} by harness :: next occurrence, due {made.due}")
        return made

    # -- the operations -------------------------------------------------------------------

    def _owner_only(self) -> None:
        problem = owner_only_problem(self.actor)
        if problem:
            raise TodoRefused("owner-only", problem)

    def _check_closing(self, evidence: str | None, by: str | None) -> tuple[str, str]:
        if evidence is None or not evidence.strip():
            raise TodoRefused(
                "no-evidence", "a close needs evidence: kind:what, e.g. walk:YYYY-MM-DD"
            )
        if not (by or "").strip():
            raise TodoRefused("no-closer", "a close needs who closed it (by)")
        bad = evidence_kinds.evidence_problem(evidence)
        if bad:
            raise TodoRefused("bad-evidence-kind", bad)
        assert by is not None
        if by not in self.actors:
            raise TodoRefused("unknown-actor", f"{by!r} is not one of {', '.join(self.actors)}")
        return evidence.strip(), by.strip()

    def close(self, task_id: str, *, evidence: str | None, by: str | None) -> Closed:
        def apply(session: _Session) -> Closed:
            lf, task = session.find(task_id)
            if not task.is_open:
                raise TodoRefused("not-open", f"{task_id} is already closed")
            ev, who = self._check_closing(evidence, by)
            task.status = "x"
            task.done = self.today().isoformat()
            task.set_field("evidence", ev)
            task.set_field("by", who)
            done = Closed(task)
            done.next_occurrence = self._after_close(session, lf, task, done.cascaded, done.notes)
            session.changed.add(lf.prefix)
            self._log(session, "close", task_id, f"evidence {ev}; closed by {who}")
            return done

        return self._write(apply)  # type: ignore[no-any-return]

    def cancel(self, task_id: str, *, evidence: str | None, by: str | None) -> Closed:
        self._owner_only()

        def apply(session: _Session) -> Closed:
            lf, task = session.find(task_id)
            if not task.is_open:
                raise TodoRefused("not-open", f"{task_id} is already closed")
            ev, who = self._check_closing(evidence, by)
            task.status = "-"
            task.cancelled = self.today().isoformat()
            task.set_field("evidence", ev)
            task.set_field("by", who)
            done = Closed(task)
            self._cascade_only(session, lf, task, done)
            session.changed.add(lf.prefix)
            self._log(session, "cancel", task_id, f"evidence {ev}; by {who}")
            return done

        return self._write(apply)  # type: ignore[no-any-return]

    def _cascade_only(self, session: _Session, lf: ListFile, task: Task, done: Closed) -> None:
        today = self.today().isoformat()
        for dep in task.deps:
            gate = lf.by_id().get(dep)
            waiting = [t for t in lf.tasks if t.is_open and t.id != task.id and dep in t.deps]
            if gate and gate.is_gate and gate.is_open and not waiting:
                gate.status, gate.done = "x", today
                gate.set_field("evidence", f"cascade:{task.id}")
                gate.set_field("by", "harness")
                done.cascaded.append(gate.id)
                session.history.append(f"close {gate.id} by harness :: cascade from {task.id}")

    def reopen(self, task_id: str) -> Task:
        self._owner_only()

        def apply(session: _Session) -> Task:
            lf, task = session.find(task_id)
            if task.is_open:
                raise TodoRefused("not-closed", f"{task_id} is not closed")
            task.status = " "
            task.done = task.cancelled = None
            task.drop_field("evidence")
            task.drop_field("by")
            session.changed.add(lf.prefix)
            self._log(session, "reopen", task_id)
            return task

        return self._write(apply)  # type: ignore[no-any-return]

    def revise(
        self,
        task_id: str,
        *,
        action: str | None = None,
        due: str | None = _UNSET,
        followup: str | None = _UNSET,
        start: str | None = _UNSET,
        priority: str | None = _UNSET,
        tags: Sequence[str] | None = None,
        deps: Sequence[str] | None = None,
        recur: str | None = _UNSET,
        undated: bool | None = None,
        fields: dict[str, str | None] | None = None,
    ) -> Task:
        self._owner_only()

        def apply(session: _Session) -> Task:
            lf, task = session.find(task_id)
            if not task.is_open:
                raise TodoRefused("not-open", f"{task_id} is closed; reopen it to revise it")
            changes: list[str] = []
            if action is not None:
                task.action = action
                changes.append("action")
            for name, value in (("due", due), ("followup", followup), ("start", start)):
                if value is not _UNSET:
                    setattr(task, name, value)
                    changes.append(f"{name}={value}")
            if priority is not _UNSET:
                if priority is not None and priority not in PRIORITY_EMOJI:
                    raise TodoRefused(
                        "bad-priority", f"{priority!r} is not one of {sorted(PRIORITY_EMOJI)}"
                    )
                task.priority = priority
                changes.append(f"priority={priority}")
            if recur is not _UNSET:
                task.recur = recur
                changes.append(f"recur={recur}")
            if tags is not None:
                task.tags = list(tags)
            if deps is not None:
                task.deps = list(deps)
            if undated is True and task.field("undated") is None:
                task.set_field("undated", "")
            elif undated is False:
                task.drop_field("undated")
            for key, value in (fields or {}).items():
                if value is None:
                    task.drop_field(key)
                else:
                    task.set_field(key, value)
                changes.append(f"{key}={value}")
            session.changed.add(lf.prefix)
            self._log(session, "revise", task_id, ", ".join(changes))
            return task

        return self._write(apply)  # type: ignore[no-any-return]

    def add(
        self,
        prefix: str,
        action: str,
        *,
        src: str,
        due: str | None = None,
        undated: bool = False,
        deps: Sequence[str] = (),
        priority: str | None = None,
        tags: Sequence[str] = (),
        fields: dict[str, str] | None = None,
        gate: bool = False,
        holder: str | None = None,
        followup: str | None = None,
        start: str | None = None,
        recur: str | None = None,
        blocks: Sequence[str] = (),
        force: bool = False,
    ) -> Task:
        self._owner_only()

        def apply(session: _Session) -> Task:
            if prefix not in session.files:
                raise TodoRefused("no-such-list", f"no list with prefix {prefix}")
            lf = session.files[prefix][1]
            clash = source_problem(src, session.tasks(), self.shared_src_kinds)
            if clash:
                raise TodoRefused("duplicate-source", clash)
            if not force and not gate:
                near = sweeps.similar_open(action, session.tasks())
                if near:
                    ids = ", ".join(t.id for t in near)
                    raise TodoRefused(
                        "near-duplicate",
                        f"{action!r} is too like {ids}; add it with force if it is new",
                    )
            if priority is not None and priority not in PRIORITY_EMOJI:
                raise TodoRefused(
                    "bad-priority", f"{priority!r} is not one of {sorted(PRIORITY_EMOJI)}"
                )
            task = Task(
                " ",
                action,
                fields=[("src", src)],
                tags=list(tags),
                id=self._next_id(session, prefix, gate),
                deps=list(deps),
                priority=priority,
                created=self.today().isoformat(),
                start=start,
                followup=followup,
                due=due,
                recur=recur,
            )
            if holder:
                task.fields.append(("holder", holder))
            task.fields += list((fields or {}).items())
            if undated:
                task.fields.append(("undated", ""))
            task.where = task.section
            lf.tasks.append(task)
            for blocked in blocks:
                _lf, other = session.find(blocked)
                other.deps.append(task.id)
            session.changed.add(prefix)
            self._log(session, "add", task.id, action)
            return task

        return self._write(apply)  # type: ignore[no-any-return]

    def skip_occurrence(
        self, head: str, when: str, *, evidence: str | None, by: str | None
    ) -> Task:
        """Account for a skipped occurrence: a cancelled task for that date, with its evidence."""
        self._owner_only()

        def apply(session: _Session) -> Task:
            lf, origin = session.find(head)
            ev, who = self._check_closing(evidence, by)
            if not valid_date(when):
                raise TodoRefused("bad-date", f"{when!r} is not a date")
            task = Task(
                "-",
                origin.action,
                fields=[("src", recurrence.occurrence_src(head, date.fromisoformat(when))),
                        ("evidence", ev), ("by", who)],
                tags=list(origin.tags),
                id=self._next_id(session, lf.prefix, False),
                priority=origin.priority,
                recur=origin.recur,
                created=self.today().isoformat(),
                due=when,
                cancelled=self.today().isoformat(),
            )  # fmt: skip
            task.where = task.section
            lf.tasks.append(task)
            session.changed.add(lf.prefix)
            self._log(session, "skip", task.id, f"occurrence {when} of {head}; {ev}")
            return task

        return self._write(apply)  # type: ignore[no-any-return]
