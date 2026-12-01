"""`kh claims check` and `kh claims gate`: the ledger of one piece, and the check gate on it."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

from knowledgeharness.citations.indexes import (
    LiveTransport,
    RecordingTransport,
    ReplayTransport,
    Transport,
)
from knowledgeharness.claims.forms import FormLimits
from knowledgeharness.claims.ledger import ClaimLedger
from knowledgeharness.claims.pipeline import check_piece
from knowledgeharness.clock import SystemClock
from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.gates import GateRegister
from knowledgeharness.refsource import FileSource, HoldingsIndex, ReferenceFormatError
from knowledgeharness.refsource.holdings import HoldingsError
from knowledgeharness.runtime.profile import InstallationProfile


def add_claims_parser(sub: Any) -> None:
    p = sub.add_parser("claims", help="the claim ledger and the check gate")
    s = p.add_subparsers(dest="claims_command")
    chk = s.add_parser("check", help="read a draft's claims and check them; write the ledger")
    chk.add_argument("draft", type=Path)
    chk.add_argument("--bib", type=Path, required=True, help="a BibTeX or CSL-JSON export")
    chk.add_argument("--piece", required=True)
    chk.add_argument("--recordings", type=Path, default=None, help="replay index responses")
    chk.add_argument("--live", action="store_true", help="ask the indexes")
    chk.add_argument("--holdings", type=Path, default=None)
    chk.add_argument("--sidecars", type=Path, default=None, help="folder with _extracts, _text")
    chk.add_argument("--words-max", type=int, default=None)
    chk.add_argument("--chars-max", type=int, default=None)
    chk.add_argument("--primary", nargs="*", default=(), help="bibliography keys of primary works")
    cal = s.add_parser(
        "calibrate",
        help="the support judge's calibration run on a public claim-support set (not the owner's)",
    )
    cal.add_argument("--model-dir", type=Path, required=True, help="the judge model's folder")
    cal.add_argument("--data-dir", type=Path, required=True, help="where the set is kept")
    cal.add_argument("--fetch", action="store_true", help="download the model and the set first")
    cal.add_argument("--n", type=int, default=500, help="pairs to draw (0 takes the whole set)")
    cal.add_argument("--cap-tokens", type=int, default=500_000_000)
    cal.add_argument("--json", type=Path, default=None, help="write the calibration record here")
    gate = s.add_parser("gate", help="decide the check gate for a piece from its ledger")
    gate.add_argument("--piece", required=True)


def run_claims(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if args.claims_command == "check":
        return _check(args, profile)
    if args.claims_command == "gate":
        return _gate(args, profile)
    if args.claims_command == "calibrate":
        from knowledgeharness.claims.calibrate_cmd import run_calibrate

        return run_calibrate(args, profile)
    print("kh claims: choose a command (check, calibrate, gate)", file=sys.stderr)
    return 2


def _check(args: argparse.Namespace, profile: InstallationProfile) -> int:
    if args.recordings is None and not args.live:
        print("refused: give --recordings DIR to replay index answers, or --live", file=sys.stderr)
        return 2
    clock = SystemClock()
    transport: Transport
    if args.live:
        transport = LiveTransport()
        if args.recordings is not None:
            transport = RecordingTransport(transport, args.recordings, clock=clock)
    else:
        transport = ReplayTransport(args.recordings)
    limits = (
        FormLimits(words_max=args.words_max, chars_max=args.chars_max)
        if args.words_max is not None or args.chars_max is not None
        else None
    )
    ctx = PfContext.start(profile, clock, "claims check")
    try:
        result = check_piece(
            root=profile.data_root,
            piece_id=args.piece,
            draft_text=args.draft.read_text(encoding="utf-8"),
            source=FileSource(args.bib),
            transport=transport,
            holdings=HoldingsIndex.load(args.holdings) if args.holdings else None,
            sidecar_root=args.sidecars,
            limits=limits,
            primary=set(args.primary),
            clock=clock,
            run_id=ctx.run_id,
            sleep=time.sleep,
        )
    except (ReferenceFormatError, HoldingsError, OSError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        ctx.finish("FAILED:claims", str(exc))
        return 1
    ctx.finish("DONE")
    print(result.header)
    for r in result.rows:
        if r["claim_kind"] == "own-argument":
            continue
        tag = f"[{r['marker']}] " if r.get("marker") is not None else ""
        print(f"{r['status']:<11} {tag}{r['claim_text']}\n            {r['cause']}")
    n_own = sum(1 for r in result.rows if r["claim_kind"] == "own-argument")
    print(f"{n_own} sentence(s) of the author's own argument listed, not checked")
    for line in result.orphans:
        print(f"ORPHANED    {line}")
    return 1 if result.ledger.unsupported() or result.orphans else 0


def _gate(args: argparse.Namespace, profile: InstallationProfile) -> int:
    clock = SystemClock()
    ctx = PfContext.start(profile, clock, "claims gate")
    ledger = ClaimLedger(profile.data_root, args.piece, clock)
    decision = GateRegister(ctx).decide_check(args.piece, ledger)
    ctx.finish("DONE")
    print(f"evidence-check {args.piece}: {decision.decision}")
    if decision.refusal_reason:
        print(decision.refusal_reason)
    for text in ledger.unchecked():
        print(f"UNCHECKED   {text}")
    return 0 if decision.decision == "PASSED" else 1
