# ruff: noqa: E501
"""`kh citations check`: run the citation check on a bibliography export."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from knowledgeharness.citations.check import run_check
from knowledgeharness.citations.indexes import (
    LiveTransport,
    RecordingTransport,
    ReplayTransport,
    Transport,
)
from knowledgeharness.clock import SystemClock
from knowledgeharness.refsource import FileSource, HoldingsIndex, ReferenceFormatError
from knowledgeharness.refsource.holdings import HoldingsError


def add_arguments(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    cit = sub.add_parser("citations", help="citation checks").add_subparsers(dest="action")
    chk = cit.add_parser("check", help="existence, metadata and retraction against two indexes")
    chk.add_argument("bib", type=Path, help="a BibTeX or CSL-JSON export")
    chk.add_argument(
        "--recordings", type=Path, default=None, help="replay index responses from here"
    )
    chk.add_argument(
        "--live", action="store_true", help="ask the indexes (with --recordings: keep the answers)"
    )
    chk.add_argument("--holdings", type=Path, default=None, help="the holdings identifier table")
    chk.add_argument("--json", action="store_true", help="print the records as JSON")


def _no_sleep(_seconds: float) -> None:
    """Replay needs no politeness: nothing is asked of an index."""


def run(args: argparse.Namespace) -> int:
    if args.recordings is None and not args.live:
        print(
            "refused: give --recordings DIR to replay recorded answers, or --live to ask the indexes",
            file=sys.stderr,
        )
        return 2
    clock = SystemClock()
    transport: Transport
    if args.live:
        transport = LiveTransport()
        if args.recordings is not None:
            transport = RecordingTransport(transport, args.recordings, clock=clock)
    else:
        transport = ReplayTransport(args.recordings)
    try:
        holdings = HoldingsIndex.load(args.holdings) if args.holdings else None
        result = run_check(
            FileSource(args.bib),
            transport=transport,
            holdings=holdings,
            clock=clock,
            sleep=time.sleep,
        )
    except (ReferenceFormatError, HoldingsError, FileNotFoundError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    records = result.records()
    if args.json:
        print(json.dumps(records, ensure_ascii=False, indent=1))
    else:
        print(result.header())
        for r in records:
            codes = ", ".join(sorted({x["code"] for x in r["reasons"]}))
            retr = r["retraction"]
            tail = (
                " RETRACTED"
                if retr["flagged"]
                else ("" if retr["checked"] == "yes" else f" retraction {retr['checked']}")
            )
            causes = "; ".join(sorted({lk["cause"] for lk in r["lookups"] if lk["cause"]}))
            print(
                f"{r['citation_key']}  {r['existence']}{'  [' + codes + ']' if codes else ''}{tail}{'  (' + causes + ')' if causes else ''}"
            )
        n_flag = sum(1 for r in records if r["flagged"])
        print(f"{len(records)} citation(s), {n_flag} flagged")
    return 1 if any(r["flagged"] for r in records) else 0
