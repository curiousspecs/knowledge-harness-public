"""`kh wiki lint` and `kh wiki search`: read-only views of a vault.

Ingest, query and rebuild need a model route and a Write Gate, which an installation attaches
(increments 9 to 11); they are the `MemoryWiki` methods.
"""

from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from typing import Any

from knowledgeharness.memory.folder import FolderStore
from knowledgeharness.memory.lint import lint_vault
from knowledgeharness.memory.obsidian import ObsidianStore

ADAPTERS = {"obsidian": ObsidianStore, "folder": FolderStore}


def add_wiki_parser(sub: Any) -> None:
    p = sub.add_parser("wiki", help="the memory wiki: lint and search a vault (read only)")
    s = p.add_subparsers(dest="wiki_command")
    for name, help_ in (("lint", "run every check over a vault"), ("search", "search its pages")):
        c = s.add_parser(name, help=help_)
        c.add_argument("--vault", type=Path, required=True)
        c.add_argument("--adapter", choices=sorted(ADAPTERS), default="obsidian")
        if name == "lint":
            c.add_argument("--today", default=None, help="the run's date, YYYY-MM-DD")
        else:
            c.add_argument("terms", nargs="+")


def run_wiki(args: argparse.Namespace) -> int:
    store = ADAPTERS[args.adapter](args.vault, None)
    if args.wiki_command == "search":
        hits = store.search(" ".join(args.terms))
        for h in hits:
            print(f"{h.path}  {h.score:.2f}  {h.snippet}")
        return 0
    if args.wiki_command == "lint":
        today = date.fromisoformat(args.today) if args.today else date.today()
        report = lint_vault(store, args.vault, today=today)
        for f in report.findings:
            where = f.page + (f" and {f.other}" if f.other else "")
            what = f.statement or f.target or f.detail
            print(f"{f.code}  {where}  {what}")
        for what, cause in report.not_checked:
            print(f"not checked: {what}: {cause}")
        print(
            f"{report.pages} pages, {report.statements} statements: {report.verified} VERIFIED, "
            f"{report.relayed} RELAYED; {len(report.findings)} findings"
        )
        return 1 if report.findings else 0
    print("usage: kh wiki lint|search --vault PATH")
    return 2
