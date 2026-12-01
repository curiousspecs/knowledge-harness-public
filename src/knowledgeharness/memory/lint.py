"""Lint: every check over a vault, read only (KH-57). A check that cannot run says so."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from knowledgeharness.memory import checks
from knowledgeharness.memory.checks import Finding, Sources
from knowledgeharness.memory.pagefmt import ParsedPage, parse_page
from knowledgeharness.memory.rawsrc import load_source, raw_folder_exists
from knowledgeharness.memory.store import MemoryStore, PageNotFound


@dataclass
class LintReport:
    findings: list[Finding] = field(default_factory=list)
    not_checked: list[tuple[str, str]] = field(default_factory=list)  # (what, cause)
    pages: int = 0
    statements: int = 0
    verified: int = 0
    relayed: int = 0

    def codes(self) -> list[str]:
        return [f.code for f in self.findings]


def load_sources(vault: Path, pages: dict[str, ParsedPage]) -> Sources:
    """Every source the pages cite: its text, or None if it cannot be read."""
    wanted = sorted({s.anchor.source for p in pages.values() for s in p.statements if s.anchor})
    out: dict[str, object] = {}
    for sid in wanted:
        try:
            out[sid] = load_source(vault, sid)
        except (FileNotFoundError, ValueError):
            out[sid] = None
    return out  # type: ignore[return-value]


def _order(f: Finding) -> tuple[str, str, str, str]:
    return (f.page, f.code, f.statement, f.target)


def lint_vault(store: MemoryStore, root: Path, *, today: date) -> LintReport:
    report = LintReport()
    pages: dict[str, ParsedPage] = {}
    links = {}
    for path in store.list_pages():
        text = store.read_page(path)
        pages[path] = parse_page(path, text)
        links[path] = store.links_in(path, text)
    report.pages = len(pages)

    sources: Sources | None = None
    if raw_folder_exists(root):
        sources = load_sources(root, pages)
    else:
        report.not_checked.append(
            (
                "source checks",
                "there is no raw/ folder in the vault, so no statement could be "
                "checked against its source",
            )
        )

    found: list[Finding] = []
    for page in pages.values():
        found += checks.unanchored(page)
        found += checks.unstructured_lines(page)
        found += checks.old_page(page, today)
        report.statements += len(page.statements)
        if sources is None:
            report.relayed += len(page.statements)
            continue
        found += checks.missing_sources(page, sources)
        found += checks.pages_out_of_range(page, sources)
        found += checks.quote_findings(page, sources)
        found += checks.precheck_findings(page, sources)
        found += checks.support_findings(page, sources)
        found += checks.hedge_findings(page, sources)
        found += checks.changed_sources(page, sources)
        found += checks.superseded_sources(page, sources)
        for st in page.statements:
            if checks.statement_status(st, sources) == "VERIFIED":
                report.verified += 1
            else:
                report.relayed += 1

    found += checks.orphan_pages(pages, links)
    found += checks.dead_links(links)
    found += checks.near_duplicates(pages)
    found += checks.contradictions(pages)

    for name, fn in (("index", checks.index_findings),):
        try:
            found += fn(store.read_page("index.md"), pages)
        except PageNotFound:
            report.not_checked.append((name, "index.md is missing"))
    try:
        found += checks.log_findings(store.read_page("log.md"))
    except PageNotFound:
        report.not_checked.append(("log", "log.md is missing"))

    report.findings = sorted(found, key=_order)
    return report
