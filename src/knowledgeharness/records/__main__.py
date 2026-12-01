# Vendored from curiousspecs/lab-harness, file src/labharness/records/__main__.py,
# at commit e4d9ee96ffcbf5c8ed6e1da7187b52574cb8af46.
# Byte for byte except that the module name labharness reads knowledgeharness.
# Do not edit here: change lab-harness and copy again. Hashes: VENDORED.json.
"""Command line: ``python -m knowledgeharness.records verify <path>``.

Exit status: 0 the file is a clean chain, 1 it is broken (or a repair failed),
2 the command line is wrong or the file cannot be read.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from knowledgeharness.records.errors import RecordStoreError
from knowledgeharness.records.store import RecordStore, VerifyReport, verify_file

EXIT_CLEAN = 0
EXIT_BROKEN = 1
EXIT_USAGE = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m knowledgeharness.records",
        description="Check or repair an append-only JSONL record store.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    verify = sub.add_parser("verify", help="walk the hash chain and report the first break")
    verify.add_argument("path", type=Path)
    verify.add_argument("--expect-count", type=int, default=None, metavar="N")
    verify.add_argument("--expect-head", default=None, metavar="SHA256")
    verify.add_argument(
        "--no-lock",
        action="store_true",
        help="do not take the store lock (creates no .lock file; a record being "
        "appended at that moment may show as a torn tail)",
    )

    recover = sub.add_parser(
        "recover", help="move a torn last line to a side file and log the repair"
    )
    recover.add_argument("path", type=Path)
    recover.add_argument("--allow-synced-path", action="store_true")
    return parser


def _print_report(report: VerifyReport) -> None:
    endings = f"LF={report.lf} CRLF={report.crlf} CR={report.bare_cr}"
    if report.brk is None:
        print(f"OK {report.path}: {report.records} record(s), head {report.head}, {endings}")
    else:
        print(
            f"BROKEN {report.path}: {report.brk} "
            f"({report.records} valid record(s) before it, {endings})"
        )


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:  # argparse: 0 for --help, 2 for a usage error
        return EXIT_CLEAN if exc.code == 0 else EXIT_USAGE

    path: Path = args.path
    if not path.is_file():
        print(f"error: {path} is not a file", file=sys.stderr)
        return EXIT_USAGE
    try:
        if args.command == "verify":
            if args.no_lock:
                report = verify_file(
                    path, expected_count=args.expect_count, expected_head=args.expect_head
                )
            else:
                report = RecordStore(path, allow_synced_path=True).verify(
                    expected_count=args.expect_count, expected_head=args.expect_head
                )
            _print_report(report)
            return EXIT_CLEAN if report.ok else EXIT_BROKEN
        result = RecordStore(path, allow_synced_path=args.allow_synced_path).recover()
    except RecordStoreError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_BROKEN
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if result is None:
        print(f"OK {path}: no torn tail, nothing moved")
    else:
        print(
            f"RECOVERED {path}: {result.fragment_bytes} byte(s) moved to "
            f"{result.quarantine_path} (sha256 {result.fragment_sha256}); "
            f"logged as record {result.record.seq}"
        )
    return EXIT_CLEAN


if __name__ == "__main__":
    sys.exit(main())
