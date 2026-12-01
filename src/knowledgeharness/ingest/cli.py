"""`kh ingest scan` (classify a deposit, write nothing), `kh ingest deposit` (ingest it),
`kh ingest ocr` (read the queued scans, then hand them back) and `kh ingest report`.

`deposit` and the hand-back that `ocr` runs build the Write Gate and the reference-manager
connection from the installation profile in one place (`ingest/connect.py`). With no write key the
gates run, the writes are planned and recorded as not sent, and the output says so."""

from __future__ import annotations

import argparse
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from knowledgeharness.clock import SystemClock
from knowledgeharness.ids import new_id
from knowledgeharness.ingest import connect, handback, pipeline, queue
from knowledgeharness.ingest.jobs import run_report_job
from knowledgeharness.ingest.ocr import EngineError, OcrSettings, TesseractEngine, ocr_queue
from knowledgeharness.ingest.pipeline import ItemResult
from knowledgeharness.ingest.report import build_report
from knowledgeharness.ingest.transcribe.cli import add_transcribe_parser, run_transcribe
from knowledgeharness.runtime.profile import InstallationProfile


def add_ingest_parser(sub: Any) -> None:
    p = sub.add_parser("ingest", help="ingestion: deposits and the ingestion report")
    s = p.add_subparsers(dest="ingest_command")
    scan = s.add_parser("scan", help="classify a deposit folder; writes nothing")
    scan.add_argument("deposit", type=Path)
    dep = s.add_parser(
        "deposit", help="ingest a deposit folder: gates, shelving, catalogue (sent only with a key)"
    )
    dep.add_argument("deposit", type=Path)
    dep.add_argument("--sources", type=Path, required=True, help="the sources tree")
    rep = s.add_parser("report", help="the ingestion report for the last cadence")
    rep.add_argument("--write", action="store_true", help="write it to the outbox and record it")
    ocr = s.add_parser("ocr", help="read the queued image-only PDFs into page-delimited sidecars")
    ocr.add_argument(
        "--sources", type=Path, required=True, help="the sources tree the file is shelved in"
    )
    ocr.add_argument(
        "--extracts",
        type=Path,
        default=None,
        help="working folder for sidecars (default: <data root>/extracts, never the shelf's)",
    )
    ocr.add_argument("--lang", default="eng", help="Tesseract language(s), e.g. eng or ell")
    ocr.add_argument("--dpi", type=int, default=300, help="render resolution (capped by page size)")
    ocr.add_argument(
        "--budget", type=float, default=None, help="stop cleanly after this many seconds"
    )
    add_transcribe_parser(s)


def run_ingest(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if args.ingest_command == "scan":
        return _scan(args, profile)
    if args.ingest_command == "deposit":
        return _deposit(args, profile)
    if args.ingest_command == "report":
        return _report(args, profile)
    if args.ingest_command == "ocr":
        return _ocr(args, profile)
    if args.ingest_command == "transcribe":
        return run_transcribe(args, profile)
    print("kh ingest: choose a command (scan, deposit, report, ocr, transcribe)", file=sys.stderr)
    return 2


def _scan(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if not args.deposit.is_dir():
        print(f"refused: {args.deposit} is not a folder", file=sys.stderr)
        return 2
    plan = pipeline.plan_deposit(args.deposit, data_root=profile.data_root)
    for name, item in plan.result.items.items():
        why = f" ({item.reasons[0]})" if item.reasons else ""
        print(f"{name}: {item.disposition}{why}")
    return 0


def _show(item: ItemResult) -> str:
    why = f" ({item.reasons[0]})" if item.reasons else ""
    key = f" record {item.record_key}" if item.record_key else ""
    return f"{item.name}: {item.disposition}{key}{why}"


def _deposit(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if not args.deposit.is_dir():
        print(f"refused: {args.deposit} is not a folder", file=sys.stderr)
        return 2
    clock = SystemClock()
    try:
        with connect.open_ingest(
            profile, sources_tree=args.sources, clock=clock, run_id=new_id("run", clock)
        ) as conn:
            print(conn.mode)
            result = pipeline.ingest_deposit(args.deposit, conn.env)
    except connect.ConnectRefused as exc:
        print(f"not checked: {exc}", file=sys.stderr)
        return 2
    for item in result.items.values():
        print(_show(item))
    for problem in result.problems:
        print(f"  {problem}")
    return 0


def _report(args: argparse.Namespace, profile: InstallationProfile) -> int:
    clock = SystemClock()
    if args.write:
        out = run_report_job(profile, clock=clock, run_id=new_id("run", clock))
        print(out.report.text, end="")
        print(f"written: {out.path}")
        return 0
    now = clock.now()
    since = now - timedelta(days=profile.ingest.report_every_days)
    print(build_report(profile.data_root, since=since, until=now).text, end="")
    return 0


def ocr_work_folder(args: argparse.Namespace, profile: InstallationProfile) -> Path:
    """Where OCR writes its working sidecars: apart from the shelf. Hand-back shelves the sidecar
    into the sources tree's `_extracts/<stem>`, which a file already named in library form shares
    with its own working folder, so the working folder is never that one."""
    return args.extracts or profile.data_root / "extracts"


def _ocr(args: argparse.Namespace, profile: InstallationProfile) -> int:
    engine = TesseractEngine.find()
    if engine is None:
        print(
            "not checked: the Tesseract binary was not found (PATH, TESSERACT_CMD, or the usual "
            "Windows install folder); install it and run again",
            file=sys.stderr,
        )
        return 2
    settings = OcrSettings(lang=args.lang, dpi=args.dpi, budget_seconds=args.budget)
    work = ocr_work_folder(args, profile)
    try:
        outcomes = ocr_queue(
            profile.data_root, work, engine=engine, settings=settings,
            clock=SystemClock(),
        )  # fmt: skip
    except EngineError as exc:
        print(f"not checked: {exc}", file=sys.stderr)
        return 2
    if not outcomes:
        print("nothing queued for OCR")
    code = 0
    for o in outcomes:
        shown = ", ".join(f"{k} {v}" for k, v in o.verdicts.items()) or "no pages read"
        print(f"{o.pdf.name}: {o.status} ({o.pages_done}/{o.pages} pages; {shown})")
        if o.error:
            print(f"  {o.error}")
            code = 1
    return max(code, run_hand_back(args.sources, profile, work))


def run_hand_back(sources: Path, profile: InstallationProfile, extracts: Path) -> int:
    """Hand every finished OCR file back to ingestion, through the gate and the reference-manager
    connection built from the profile. Nothing to hand back builds nothing."""
    if not any(
        handback.ready_for_handback(e) for e in queue.read_queue(profile.data_root, queue.OCR)
    ):
        return 0
    clock = SystemClock()
    try:
        with connect.open_ingest(
            profile, sources_tree=sources, clock=clock, run_id=new_id("run", clock)
        ) as conn:
            print(f"hand-back: {conn.mode}")
            done = handback.hand_back(conn.env, extracts)
    except connect.ConnectRefused as exc:
        print(f"hand-back: not checked: {exc}; the files wait in the queue", file=sys.stderr)
        return 2
    for item in done:
        sent = "" if item.disposition == pipeline.NOT_SENT else " [handed back]"
        print(_show(item) + sent)
    return 0
