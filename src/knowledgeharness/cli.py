"""`kh`: the harness's command line."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.citations import cli as _citations_cli
from knowledgeharness.claims.cli import add_claims_parser, run_claims
from knowledgeharness.clock import SystemClock
from knowledgeharness.fixtures import (
    FixtureStale,
    IsolationBreach,
    check_hashes,
    check_manifest,
    list_fixtures,
)
from knowledgeharness.fixtures import prepare_run as _prepare_run
from knowledgeharness.ingest.cli import add_ingest_parser, run_ingest
from knowledgeharness.memory.cli import add_wiki_parser, run_wiki
from knowledgeharness.paths import default_data_root, fixtures_root
from knowledgeharness.projects.cli import add_project_parser, run_project
from knowledgeharness.runtime.artifacts import trace
from knowledgeharness.runtime.gateway import Router
from knowledgeharness.runtime.installer import apply_plan, install_plan
from knowledgeharness.runtime.modules import (
    BUILTIN_CATALOGUE,
    LoadedModules,
    ModuleNotBuilt,
    ModuleSpec,
    UnknownModule,
    load_modules,
)
from knowledgeharness.runtime.profile import InstallationProfile, ProfileError, load_profile
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunReader, request_stop, start_detached
from knowledgeharness.runtime.schedule import JobDef, Scheduler
from knowledgeharness.store import verify
from knowledgeharness.store.conformance import check_vectors
from knowledgeharness.store.vendoring import drift, load_manifest
from knowledgeharness.todos.cli import add_todo_parser, run_todo


def _parser(loaded: LoadedModules | None = None) -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kh", description="Knowledge-work harness.")
    p.add_argument("--profile", type=Path, default=None, help="the installation profile (TOML)")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("version", help="print the harness version")

    rec = sub.add_parser("records", help="record store tools").add_subparsers(dest="action")
    v = rec.add_parser("verify", help="verify a store and its head anchor")
    v.add_argument("path", type=Path)
    c = rec.add_parser("conformance", help="check the record-format test vectors")
    c.add_argument("vectors", type=Path)
    d = rec.add_parser("drift", help="check the vendored record store against its manifest")
    d.add_argument(
        "--source", type=Path, default=None, help="a lab-harness src/labharness/records to compare"
    )

    fx = sub.add_parser("fixtures", help="fixture tools").add_subparsers(dest="action")
    chk = fx.add_parser("check", help="check every fixture's input hashes")
    chk.add_argument("--root", type=Path, default=None)
    prep = fx.add_parser("prepare", help="copy a fixture's inputs into a new run folder")
    prep.add_argument("fixture")
    prep.add_argument("run_dir", type=Path)
    prep.add_argument("--root", type=Path, default=None)

    _citations_cli.add_arguments(sub)

    mods = sub.add_parser("modules", help="optional modules").add_subparsers(dest="action")
    mods.add_parser("list", help="which modules are on, and what each exposes")

    runs = sub.add_parser("runs", help="detached runs").add_subparsers(dest="action")
    chk = runs.add_parser("check", help="age-check every run's heartbeat; exit 1 if one is stale")
    chk.add_argument("--repair", action="store_true", help="record stale runs and keep torn writes")
    stop = runs.add_parser("stop", help="ask a run to stop")
    stop.add_argument("run_id")

    sch = sub.add_parser("schedule", help="the job table").add_subparsers(dest="action")
    sch.add_parser("list", help="jobs, next due times, cutoffs")
    sch.add_parser("run-due", help="run what is due; run missed jobs inside their cutoff once")
    ins = sch.add_parser("install", help="register run-due with the operating system's scheduler")
    ins.add_argument("--apply", action="store_true", help="change this machine (default: print)")

    gw = sub.add_parser("gateway", help="the model gateway").add_subparsers(dest="action")
    routes = gw.add_parser("routes", help="where each task type would run")
    routes.add_argument("tasks", nargs="*")

    sub.add_parser("trace", help="trace artifacts to runs; exit 1 on an orphan")

    add_project_parser(sub)
    add_todo_parser(sub)
    add_claims_parser(sub)
    add_wiki_parser(sub)
    add_ingest_parser(sub)

    for name in sorted(loaded.enabled if loaded else ()):
        mod = sub.add_parser(name, help=f"module {name}").add_subparsers(dest="module_command")
        for key in sorted(k for k in loaded.commands if k.startswith(f"{name} ")):  # type: ignore[union-attr]
            cmd = mod.add_parser(key.split(" ", 1)[1])
            cmd.add_argument("args", nargs="*")
    return p


_NO_PROFILE = {"version", "records", "fixtures", "citations", "wiki"}


def _load(
    profile_arg: Path | None, catalogue: Mapping[str, ModuleSpec]
) -> tuple[InstallationProfile | None, LoadedModules | None, str | None]:
    path = profile_arg or (Path(os.environ["KH_PROFILE"]) if os.environ.get("KH_PROFILE") else None)
    try:
        if path is not None:
            profile = load_profile(path)
        else:
            default = default_data_root() / "profile.toml"
            profile = (
                load_profile(default)
                if default.exists()
                else InstallationProfile(data_root=default_data_root())
            )
        return profile, load_modules(profile, catalogue), None
    except (ProfileError, UnknownModule, ModuleNotBuilt) as exc:
        return None, None, str(exc)


def main(
    argv: Sequence[str] | None = None,
    *,
    catalogue: Mapping[str, ModuleSpec] = BUILTIN_CATALOGUE,
) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--profile", type=Path, default=None)
    known, _rest = pre.parse_known_args(argv)
    profile, loaded, problem = _load(known.profile, catalogue)
    parser = _parser(loaded)
    args = parser.parse_args(argv)
    cmd, action = args.command, getattr(args, "action", None)

    if cmd is not None and cmd not in _NO_PROFILE:
        if profile is None or loaded is None:
            print(f"refused: {problem}", file=sys.stderr)
            return 1
        return _runtime(cmd, action, args, profile, loaded, catalogue, known.profile)

    if cmd == "version":
        print(f"knowledgeharness {__version__}")
        return 0
    if cmd == "records" and action == "verify":
        report = verify(args.path)
        print(report.describe())
        return 0 if report.ok else 1
    if cmd == "records" and action == "conformance":
        results = check_vectors(args.vectors)
        for r in results:
            print(f"{'agrees' if r.agrees else 'DIFFERS'}  {r.name}: {r.detail}")
        return 0 if results and all(r.agrees for r in results) else 1
    if cmd == "records" and action == "drift":
        problems = drift(source_dir=args.source)
        commit = load_manifest().commit
        if not problems:
            print(f"vendored record store matches lab-harness {commit}")
            return 0
        for prob in problems:
            print(f"DRIFT  {prob}")
        return 1
    if cmd == "fixtures" and action == "check":
        root = args.root or fixtures_root()
        status = 0
        for name in list_fixtures(root):
            problems = check_hashes(root, name)
            print(f"{name}: {'inputs match' if not problems else 'STALE'}")
            for prob in problems:
                print(f"  {prob}")
            status = status or (1 if problems else 0)
        listed = check_manifest(root)
        print(f"manifest: {'every file listed and matching' if not listed else 'STALE'}")
        for prob in listed:
            print(f"  {prob}")
        return status or (1 if listed else 0)
    if cmd == "fixtures" and action == "prepare":
        root = args.root or fixtures_root()
        try:
            run = _prepare_run(root, args.fixture, args.run_dir)
        except (FixtureStale, IsolationBreach, FileExistsError) as exc:
            print(f"refused: {exc}", file=sys.stderr)
            return 1
        print(f"run folder ready: {run}")
        return 0

    if cmd == "citations" and action == "check":
        return _citations_cli.run(args)
    if cmd == "wiki":
        return run_wiki(args)

    parser.print_help()
    return 2


def _starter(profile: InstallationProfile) -> Callable[[JobDef, str, str], None]:
    def start(job: JobDef, run_id: str, trigger: str) -> None:
        start_detached(
            profile,
            job.command,
            clock=SystemClock(),
            job_id=job.id,
            trigger=trigger,
            declared_writes=job.declared_writes,
            run_id=run_id,
        )

    return start


def _runtime(
    cmd: str,
    action: str | None,
    args: argparse.Namespace,
    profile: InstallationProfile,
    loaded: LoadedModules,
    catalogue: Mapping[str, ModuleSpec],
    profile_path: Path | None,
) -> int:
    clock = SystemClock()
    if cmd == "project":
        return run_project(args, profile)
    if cmd == "todo":
        return run_todo(args, profile)
    if cmd == "claims":
        return run_claims(args, profile)
    if cmd == "ingest":
        return run_ingest(args, profile)
    if cmd == "modules" and action == "list":
        for name, spec in sorted(catalogue.items()):
            state = "on" if name in loaded.enabled else ("off" if spec.built else "off (not built)")
            print(f"{name}: {state}: {spec.summary}")
            if name in loaded.enabled:
                for key in sorted(k for k in loaded.commands if k.startswith(f"{name} ")):
                    print(f"  command {key}")
                for job in (j for j in loaded.jobs if j.id.startswith(f"{name}.")):
                    print(f"  job {job.id} at {job.at}")
                for scope in spec.scopes:
                    print(f"  scope {scope}")
        return 0
    if cmd == "runs" and action == "check":
        reader = RunReader(profile, clock)
        statuses = reader.repair() if args.repair else [s for s in reader.scan()]
        stale = False
        for st in reader.scan() if args.repair else statuses:
            stale = stale or st.state == "STALE"
            age = "" if st.heartbeat_age_s is None else f" heartbeat {st.heartbeat_age_s:.0f}s ago"
            print(f"{st.run_id} {st.state}{age}")
        if not statuses and not args.repair:
            print("no runs")
        return 1 if stale and not args.repair else 0
    if cmd == "runs" and action == "stop":
        request_stop(profile, args.run_id)
        print(f"stop requested for {args.run_id}")
        return 0
    if cmd == "schedule" and action in ("list", "run-due"):
        if not loaded.jobs:
            print("no jobs: no module that is on defines one")
            return 0
        sched = Scheduler(profile, loaded.jobs, clock=clock, start=_starter(profile))
        if action == "list":
            for row in sched.table():
                print(f"{row.job_id} next {row.next_due.isoformat()} cutoff {row.cutoff_s:.0f}s")
            return 0
        for out in sched.run_due():
            print(f"{out.job_id} {out.outcome} missed {out.missed_count}")
        return 0
    if cmd == "schedule" and action == "install":
        plan = install_plan(
            sys.platform,
            profile_path or default_data_root() / "profile.toml",
            python=sys.executable,
        )
        print(plan.entry)
        if args.apply:
            print(apply_plan(plan))
        return 0
    if cmd == "gateway" and action == "routes":
        quality = QualityRecords(profile, clock)
        tasks = args.tasks or sorted({str(r["task_type"]) for r in _quality_rows(profile)})
        for task, route in Router(profile, quality).table(tasks).items():
            steps = "".join(f" [{e.frm} -> {e.to}: {e.reason}]" for e in route.escalations)
            print(f"{task}: {route.route} {route.model or ''}{steps}".rstrip())
        return 0
    if cmd == "trace":
        report = trace(profile)
        print(f"{len(report.artifacts)} artifact(s) traced to a run and its inputs")
        for orphan in report.orphans:
            print(f"ORPHAN {orphan.path}: {orphan.reason}")
        return 1 if report.orphans else 0
    if cmd in loaded.enabled:
        key = f"{cmd} {args.module_command}"
        return loaded.commands[key](args.args)
    return 2


def _quality_rows(profile: InstallationProfile) -> list[dict[str, Any]]:
    from knowledgeharness.runtime.stores import read_data

    return read_data(profile.path("quality.jsonl"), "quality")


if __name__ == "__main__":
    raise SystemExit(main())
