"""`kh project ...`: scaffold, register, check, reports, rulings and gates from the command line.

Projects live under `<data root>/projects/` (decision D14). Every command that writes a record
starts a manual run first, so each record names a run.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from knowledgeharness.clock import SystemClock
from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.deadlines import CalEvent, load_calendar_export
from knowledgeharness.projects.gates import DECISIONS, GateRefused, GateRegister
from knowledgeharness.projects.project import (
    Project,
    ProjectNotLoadable,
    load_project,
    load_projects,
)
from knowledgeharness.projects.register import REGISTER_NAME, regenerate_register
from knowledgeharness.projects.report import (
    movement,
    project_findings,
    record_seen,
    standup_report,
    status_report,
    weekly_review,
    write_report,
)
from knowledgeharness.projects.rulings import RulingRegister
from knowledgeharness.projects.scaffold import DRAFTS, ScaffoldRefused, scaffold_project
from knowledgeharness.runtime.profile import InstallationProfile


def add_project_parser(sub: Any) -> None:
    p = sub.add_parser("project", help="projects: scaffold, register, checks, reports, gates")
    s = p.add_subparsers(dest="project_command")

    new = s.add_parser("new", help="scaffold a project from the template")
    new.add_argument("--title", required=True)
    new.add_argument("--priority", type=int, required=True)
    new.add_argument("--deliverable", choices=sorted(DRAFTS), default="paper")
    new.add_argument("--stage", default="IDEA")

    reg = s.add_parser("register", help="regenerate the register; report a hand edit")
    reg.add_argument(
        "--replace-edited", action="store_true", help="overwrite a hand-edited register"
    )

    for name, text in (
        ("check", "every finding over a project, or over all"),
        ("standup", "the standup report"),
        ("review", "the weekly review"),
        ("status", "the status report with its VERIFIED and RELAYED lists"),
    ):
        c = s.add_parser(name, help=text)
        c.add_argument("project", nargs="?", default=None)
        c.add_argument("--calendar", type=Path, default=None, help="a calendar export (JSON)")
        c.add_argument("--on", default=None, help="the date to check as of (YYYY-MM-DD)")
        c.add_argument(
            "--claims", default=None, help="the status-claims file, relative to the project"
        )

    rul = s.add_parser("ruling", help="the rulings register").add_subparsers(dest="ruling_command")
    imp = rul.add_parser("import", help="import a project's rulings/ items once")
    imp.add_argument("project")
    add = rul.add_parser("add", help="record a ruling in the owner's words")
    add.add_argument("--statement", required=True)
    add.add_argument("--words", required=True)
    add.add_argument("--source", required=True)
    add.add_argument("--effective", required=True)
    add.add_argument("--supersedes", default=None)
    chk = rul.add_parser("check", help="check a statement against the rulings")
    chk.add_argument("statement")
    chk.add_argument("--on", default=None)

    gate = s.add_parser("gate", help="owner gates").add_subparsers(dest="gate_command")
    rec = gate.add_parser("record", help="record the owner's decision at a gate")
    rec.add_argument("piece")
    rec.add_argument("--scheme", required=True, choices=("programme", "piece"))
    rec.add_argument("--gate", required=True)
    rec.add_argument("--decision", required=True, choices=DECISIONS)
    rec.add_argument("--words", required=True)
    rec.add_argument("--source", required=True)
    adv = gate.add_parser("advance", help="may the piece move past a gate?")
    adv.add_argument("piece")
    adv.add_argument("--scheme", required=True, choices=("programme", "piece"))
    adv.add_argument("--past", required=True)


def _day(text: str | None, ctx: PfContext) -> date:
    return date.fromisoformat(text) if text else ctx.today()


def _calendar(path: Path | None) -> Callable[[], list[CalEvent]] | None:
    if path is None:
        return None
    return lambda: load_calendar_export(path)


def _targets(root: Path, wanted: str | None) -> list[Project]:
    if wanted:
        return [load_project(root / wanted)]
    return load_projects(root)[0]


def run_project(args: argparse.Namespace, profile: InstallationProfile) -> int:
    command = args.project_command
    if command is None:
        print(
            "kh project: choose a command (new, register, check, standup, review, status, "
            "ruling, gate)",
            file=sys.stderr,
        )
        return 2
    ctx = PfContext.start(profile, SystemClock(), f"project {command}")
    try:
        code = _dispatch(args, ctx)
    except (ScaffoldRefused, GateRefused, ProjectNotLoadable, ValueError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        ctx.finish("FAILED:project", str(exc))
        return 1
    ctx.finish("DONE")
    return code


def _dispatch(args: argparse.Namespace, ctx: PfContext) -> int:
    root = ctx.profile.path("projects")
    command = args.project_command
    if command == "new":
        made = scaffold_project(
            ctx,
            root,
            title=args.title,
            priority=args.priority,
            deliverable=args.deliverable,
            stage=args.stage,
        )
        print(f"{made.project_id} created at {made.path}")
        for name in made.files:
            print(f"  {name}")
        if not made.register.written:
            print(f"register not updated ({made.register.state}): run `kh project register`")
        return 0
    if command == "register":
        result = regenerate_register(ctx, root, replace_edited=args.replace_edited)
        if result.state == "edited" and not result.written:
            print(f"{REGISTER_NAME} was edited by hand and was not overwritten:")
            for diff in result.differences:
                print(f"  {diff}")
            return 1
        print((root / REGISTER_NAME).read_text(encoding="utf-8"), end="")
        return 0
    if command == "ruling":
        return _ruling(args, ctx, root)
    if command == "gate":
        return _gate(args, ctx)
    return _reports(args, ctx, root)


def _ruling(args: argparse.Namespace, ctx: PfContext, root: Path) -> int:
    register = RulingRegister(ctx)
    if args.ruling_command == "import":
        result = register.import_items(load_project(root / args.project))
        print(f"imported {result.added}, already imported {result.skipped}")
        return 0
    if args.ruling_command == "add":
        rul_id = register.add(
            statement=args.statement,
            owner_words=args.words,
            source=args.source,
            effective=date.fromisoformat(args.effective),
            supersedes=args.supersedes,
        )
        print(rul_id)
        return 0
    if args.ruling_command == "check":
        verdict = register.check(args.statement, _day(args.on, ctx))
        print("allowed" if verdict.allowed else f"BLOCKED: {verdict.reason}")
        return 0 if verdict.allowed else 1
    print("kh project ruling: choose import, add or check", file=sys.stderr)
    return 2


def _gate(args: argparse.Namespace, ctx: PfContext) -> int:
    gates = GateRegister(ctx)
    if args.gate_command == "record":
        print(
            gates.record(
                args.piece,
                args.scheme,
                args.gate,
                args.decision,
                owner_words=args.words,
                words_source=args.source,
            )
        )
        return 0
    if args.gate_command == "advance":
        result = gates.advance(args.piece, args.scheme, past=args.past)
        print("advanced" if result.ok else f"REFUSED: {result.reason}")
        return 0 if result.ok else 1
    print("kh project gate: choose record or advance", file=sys.stderr)
    return 2


def _reports(args: argparse.Namespace, ctx: PfContext, root: Path) -> int:
    today = _day(args.on, ctx)
    projects = _targets(root, args.project)
    if not projects:
        print("no projects")
        return 0
    rulings = RulingRegister(ctx)
    calendar = _calendar(args.calendar)
    status = 0
    for project in projects:
        if args.project_command == "status":
            if not args.claims:
                raise ValueError("status needs --claims, the claims file inside the project")
            rep = status_report(project, args.claims, today=today, rulings=rulings)
            print(rep.text, end="")
            try:
                write_report(ctx, rep)
            except FileExistsError:
                print("(a report for this day and project was already written)")
            continue
        found = project_findings(
            ctx,
            project,
            projects_root=root,
            today=today,
            calendar=calendar,
            rulings=rulings,
            claims=args.claims,
        )
        if args.project_command == "standup":
            print(standup_report(found), end="")
        elif args.project_command == "review":
            print(weekly_review(found, movement(ctx, project)), end="")
        else:
            print(f"{project.id} {project.title}")
            for line in found.lines():
                print(f"  {line}")
            for note in found.not_checked:
                print(f"  not checked: {note}")
            written = record_seen(ctx, project)
            print(f"  ({written} item record(s) written)")
            status = status or (1 if found.lines() else 0)
    return status
