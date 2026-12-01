"""`kh todo ...`: the to-do module from the command line.

Exit codes follow the owner's existing tool: 0 ok, 1 lint errors or findings, 2 refused with
nothing written, 3 the lock is busy. The lists live under `<data root>/todos/`.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from knowledgeharness.clock import FixedClock, SystemClock
from knowledgeharness.reader.adapters import FileExportAdapter
from knowledgeharness.reader.items import Canary, Window
from knowledgeharness.reader.reader import UnifiedReader
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.todos.drift import check_drift
from knowledgeharness.todos.grammar import Task, render_task
from knowledgeharness.todos.importer import export_list, import_lists
from knowledgeharness.todos.lint import ERROR
from knowledgeharness.todos.store import TodoBusy, TodoRefused, TodoStore


def add_todo_parser(sub: Any) -> None:
    p = sub.add_parser("todo", help="to-dos: lint, list, add, close, sweep, import")
    p.add_argument(
        "--folder", type=Path, default=None, help="the list folder (default: data root/todos)"
    )
    p.add_argument("--as", dest="actor", default="owner", help="who is acting")
    p.add_argument("--on", default=None, help="today, as YYYY-MM-DD (default: the system date)")
    p.add_argument("--lock-timeout", type=float, default=5.0)
    p.add_argument(
        "--shared-src-kind", action="append", default=[], help="a @src kind that may repeat"
    )
    s = p.add_subparsers(dest="todo_command")
    s.add_parser("lint", help="lint every list; exit 1 on an error")
    ls = s.add_parser("list", help="list tasks")
    ls.add_argument("--section", choices=("open", "gates", "closed", "all"), default="open")
    add = s.add_parser("add", help="add a task")
    add.add_argument("prefix")
    add.add_argument("action")
    add.add_argument("--src", required=True)
    add.add_argument("--due")
    add.add_argument("--undated", action="store_true")
    add.add_argument("--priority")
    add.add_argument("--tag", action="append", default=[])
    add.add_argument("--dep", action="append", default=[])
    add.add_argument("--recur")
    add.add_argument("--force", action="store_true", help="allow a near-duplicate")
    for name in ("close", "cancel"):
        c = s.add_parser(name, help=f"{name} a task with evidence")
        c.add_argument("task_id")
        c.add_argument("--evidence")
        c.add_argument("--by")
    ro = s.add_parser("reopen", help="reopen a closed task")
    ro.add_argument("task_id")
    s.add_parser("reconcile", help="record hand edits and make due follow-ups")
    sw = s.add_parser("sweep", help="duplicates, overdue gates, skipped occurrences, drift")
    sw.add_argument("--calendar-export", type=Path, default=None)
    sw.add_argument("--canary", default=None, help="the id of an event known to be on the calendar")
    sw.add_argument("--days", type=int, default=365)
    imp = s.add_parser("import", help="import existing list files, once")
    imp.add_argument("files", nargs="+", type=Path)
    exp = s.add_parser("export", help="write a list out as stored")
    exp.add_argument("prefix")
    exp.add_argument("dest", type=Path)


def _today(args: argparse.Namespace) -> date | None:
    return date.fromisoformat(args.on) if args.on else None


def _store(args: argparse.Namespace, profile: InstallationProfile) -> TodoStore:
    on = _today(args)
    clock = FixedClock(datetime.combine(on, time(12), tzinfo=UTC)) if on else SystemClock()
    return TodoStore(
        args.folder or profile.path("todos"),
        clock=clock,
        actor=args.actor,
        tz=profile.tzinfo,
        shared_src_kinds=("talk", "owner", "legacy", *args.shared_src_kind),
        lock_timeout=args.lock_timeout,
    )


def run_todo(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if args.todo_command is None:
        print("kh todo: choose a command (lint, list, add, close, cancel, reopen, reconcile, "
              "sweep, import, export)", file=sys.stderr)  # fmt: skip
        return 2
    store = _store(args, profile)
    try:
        return _dispatch(args, store, profile)
    except TodoRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except TodoBusy as exc:
        print(f"busy: {exc}", file=sys.stderr)
        return 3


def _line(task: Task) -> str:
    return render_task(task)


def _dispatch(args: argparse.Namespace, store: TodoStore, profile: InstallationProfile) -> int:
    cmd = args.todo_command
    if cmd == "lint":
        found = store.lint()
        for f in found:
            print(f.describe())
        legacy = store.legacy_files()
        for path in legacy:
            print(f"- legacy {path.name}: no prefix in its front matter; never parsed or written")
        errors = sum(1 for f in found if f.level == ERROR)
        print(f"{errors} error(s), {len(found) - errors} warning(s)")
        return 1 if errors else 0
    if cmd == "list":
        for task in store.tasks():
            if args.section in ("all", task.section):
                print(_line(task))
        return 0
    if cmd == "add":
        task = store.add(
            args.prefix, args.action, src=args.src, due=args.due, undated=args.undated,
            priority=args.priority, tags=args.tag, deps=args.dep, recur=args.recur,
            force=args.force,
        )  # fmt: skip
        print(task.id)
        return 0
    if cmd in ("close", "cancel"):
        fn = store.close if cmd == "close" else store.cancel
        done = fn(args.task_id, evidence=args.evidence, by=args.by)
        print(f"{done.task.id} {'closed' if cmd == 'close' else 'cancelled'}")
        for gate in done.cascaded:
            print(f"  gate {gate} closed with it")
        for note in done.notes:
            print(f"  note: {note}")
        if done.next_occurrence is not None:
            print(f"  next occurrence {done.next_occurrence.id} due {done.next_occurrence.due}")
        return 0
    if cmd == "reopen":
        print(f"{store.reopen(args.task_id).id} reopened")
        return 0
    if cmd == "reconcile":
        result = store.reconcile()
        for label, ids in (("ticked", result.ticked), ("unticked", result.unticked),
                           ("adopted", result.adopted), ("deleted", result.deleted)):  # fmt: skip
            for task_id in ids:
                print(f"{label} {task_id}")
        for task_id in result.followups:
            print(f"added follow-up {task_id} for an overdue gate")
        if result.prose:
            print(f"moved {result.prose} prose line(s) to the history")
        if not result.changed:
            print("nothing to reconcile")
        return 0
    if cmd == "import":
        report = import_lists(store, args.files)
        print(report.describe(), end="")
        return 1 if report.not_parsed else 0
    if cmd == "export":
        export_list(store, args.prefix, args.dest)
        print(f"{args.prefix} written to {args.dest}")
        return 0
    return _sweep(args, store, profile)


def _sweep(args: argparse.Namespace, store: TodoStore, profile: InstallationProfile) -> int:
    swept = store.sweep()
    for finding in swept.findings:
        print(finding.describe())
    for f in swept.lint:
        if f.level == ERROR:
            print(f.describe())
    count = len(swept.findings) + sum(1 for f in swept.lint if f.level == ERROR)
    if args.calendar_export is None:
        print("calendar: not checked (no calendar was given)")
        return 1 if count else 0
    today = store.today()
    start = datetime.combine(today - timedelta(days=30), time(0), tzinfo=UTC)
    window = Window(start, start + timedelta(days=args.days + 30))
    source = "cal:export"
    clock = (
        SystemClock()
        if args.on is None
        else FixedClock(datetime.combine(today, time(12), tzinfo=UTC))
    )
    with UnifiedReader.open(profile.data_root, clock=clock, run_id="manual") as reader:
        reader.register(
            FileExportAdapter(source, "event", args.calendar_export),
            canary=Canary(args.canary) if args.canary else None,
        )
        drift = check_drift(store.tasks(), reader, source, window)
    if drift.not_checked is not None:
        print(f"calendar: {drift.describe()}")
        return 1
    for df in drift.findings:
        print(df.describe())
    print(f"calendar: {drift.checked} linked task(s) checked")
    return 1 if count or drift.findings else 0
