"""The ingestion report (KH-65, D34): what was ingested in a period and what was not.

Written on the profile's cadence, after the fact: nothing in it waits for an answer. Order, as
the owner's weekly report ordered it: what needs a look first, then the works to acquire by
hand, then what is queued, then everything ingested, then duplicates and refusals. Every
ingested item has its record key, shelf, gate results and notes on one line.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.ingest import records
from knowledgeharness.store import open_run

HELD = (
    "HELD-OCR",
    "HELD-TRANSCRIPTION",
    "HELD-IDENTITY",
    "HELD-NAME",
    "HELD-NO-TITLE",
    "HELD-WRITE",
    "SHELVED-UNCATALOGUED",
)
SKIPPED = ("DUPLICATE-EXACT", "DUPLICATE-NEAR", "DUPLICATE-HELD", "REFUSED")


@dataclass(frozen=True)
class Report:
    text: str
    since: datetime
    until: datetime
    ingested: int
    acquire: int
    needs_a_look: int
    lines: dict[str, list[str]]

    def briefing_lines(self) -> list[str]:
        """The report as the briefing carries it: the counts, then each acquisition and each
        item that needs a look, then each item ingested."""
        head = (
            f"{self.ingested} ingested, {self.acquire} to acquire by hand, {self.needs_a_look} "
            f"needing a look ({self.since.date().isoformat()} to {self.until.date().isoformat()})"
        )
        return [
            head,
            *self.lines["Needs a look"],
            *self.lines["Acquire by hand"],
            *self.lines["Ingested"],
        ]


def in_period(ts: datetime, since: datetime, until: datetime) -> bool:
    return since <= ts <= until


def acquire_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The works that have to be acquired by hand: each a refused capture whose manifest line
    names the work. A work is listed once, whatever number of captures failed for it."""
    seen: set[str] = set()
    out = []
    for item in items:
        work = item.get("wanted")
        if work and work["title"] not in seen:
            seen.add(work["title"])
            out.append(item)
    return out


def _gates(item: dict[str, Any]) -> str:
    g = item.get("gates") or {}
    extracted = f"extracted {item['pages']} pages" if item.get("pages") else "no extraction"
    parts = [
        f"identity {item.get('identity') or 'n/a'}",
        f"dedup {g.get('dedup', 'n/a')}",
        f"refusal {g.get('refusal', 'n/a')}",
        extracted,
        f"receipt {g.get('receipt', 'n/a')}",
    ]
    return "; ".join(parts) + ("; " + "; ".join(item["notes"]) if item.get("notes") else "")


def _name(item: dict[str, Any]) -> str:
    return Path(item["shelved_path"]).name if item.get("shelved_path") else str(item["file"])


def superseded(item: dict[str, Any], items: list[dict[str, Any]]) -> bool:
    """A QUEUED-OCR or QUEUED-TRANSCRIPTION row is replaced by the row ingestion wrote when the
    run was handed back."""
    field = {"QUEUED-OCR": "from_ocr", "QUEUED-TRANSCRIPTION": "from_transcription"}.get(
        item["disposition"]
    )
    return field is not None and any(
        other.get(field)
        and other.get("sha256") == item.get("sha256")
        and other.get("file") == item.get("file")
        for other in items
    )


def _lines(items: list[dict[str, Any]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {
        "Needs a look": [], "Acquire by hand": [], "Queued": [], "Ingested": [],
        "Duplicates and refusals": [],
    }  # fmt: skip
    for item in items:
        disposition = item["disposition"]
        if superseded(item, items):
            continue
        if disposition in HELD or (disposition == "INGESTED" and item.get("unsure")):
            why = "; ".join(item.get("reasons") or []) if disposition != "INGESTED" else ""
            flagged = "; ".join(item.get("unsure") or [])
            out["Needs a look"].append(
                f"- {item['file']}  {disposition}  {why or flagged}".rstrip()
                + (f"  ({flagged})" if why and flagged else "")
            )
        if disposition == "INGESTED":
            out["Ingested"].append(
                f"- {_name(item)}  record {item['record_key']}  shelf {item['shelf']}"
                f"  | {_gates(item)}"
            )
        elif disposition == "QUEUED-OCR":
            out["Queued"].append(
                f"- {item['file']}  OCR queued ({item.get('source_pages')} pages): {_why(item)}"
            )
        elif disposition == "PLANNED-NOT-SENT":
            out["Queued"].append(
                f"- {item['file']}  planned, not sent ({'; '.join(item.get('planned') or [])}): "
                f"{_why(item)}"
            )
        elif disposition == "QUEUED-TRANSCRIPTION":
            out["Queued"].append(f"- {item['file']}  transcription queued: {_why(item)}")
        elif disposition in SKIPPED:
            out["Duplicates and refusals"].append(f"- {item['file']}  {disposition}: {_why(item)}")
    for item in acquire_items(items):
        w = item["wanted"]
        where = f"; the page was {w['url']}" if w.get("url") else ""
        cite = f", {w['citation']}" if w.get("citation") else ""
        out["Acquire by hand"].append(
            f'- {w["authors"]}, "{w["title"]}"{cite}'
            f"  -- the capture {item['file']} was not the work{where}"
        )
    return out


def _why(item: dict[str, Any]) -> str:
    reasons = list(item.get("reasons") or [])
    if item.get("duplicate_of") and item["disposition"] != "REFUSED":
        reasons.insert(0, f"of {item['duplicate_of']}")
    if item.get("jaccard") and item["disposition"] == "DUPLICATE-NEAR":
        reasons.insert(0, f"Jaccard {item['jaccard']:.2f}")
    return "; ".join(str(r) for r in reasons)


def build_report(data_root: Path, *, since: datetime, until: datetime) -> Report:
    items = [
        d for ts, d in records.timed_rows(data_root, "ingest_item") if in_period(ts, since, until)
    ]
    lines = _lines(items)
    text = (
        f"Ingestion report, {since.astimezone(UTC).date().isoformat()} to "
        f"{until.astimezone(UTC).date().isoformat()} (UTC)\n"
        "Written after the fact: nothing here waited for an answer. Plain text.\n"
    )
    empty = {
        "Needs a look": "Nothing needs a look.",
        "Acquire by hand": "Nothing to acquire by hand.",
        "Queued": "Nothing queued.",
        "Ingested": "Nothing ingested in the period.",
        "Duplicates and refusals": "None.",
    }
    for title, body in lines.items():
        text += f"\n## {title}\n" + "\n".join(body or [empty[title]]) + "\n"
    return Report(
        text, since, until, len(lines["Ingested"]), len(lines["Acquire by hand"]),
        len(lines["Needs a look"]), lines,
    )  # fmt: skip


@dataclass(frozen=True)
class ReportFile:
    path: Path
    report: Report
    report_id: str


def write_report(
    data_root: Path, *, since: datetime, until: datetime, clock: Clock, run_id: str
) -> ReportFile:
    """Write the report once to `outbox/ingestion/<date>-ingestion.txt` and one record for it.
    A second report for the same date is refused."""
    report = build_report(data_root, since=since, until=until)
    path = (
        Path(data_root)
        / "outbox"
        / "ingestion"
        / f"{until.astimezone(UTC).date().isoformat()}-ingestion.txt"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as fh:
        fh.write(report.text)
    report_id = new_id("brf", clock)
    with open_run(Path(data_root) / records.STORE, clock=clock) as writer:
        writer.append(
            {
                "kind": "ingest_report", "report_id": report_id, "since": since.isoformat(),
                "until": until.isoformat(), "ingested": report.ingested,
                "acquire": report.acquire, "needs_a_look": report.needs_a_look,
                "text_ref": f"outbox/ingestion/{path.name}", "run_id": run_id,
                "component": records.COMPONENT, "harness_version": __version__,
            }
        )  # fmt: skip
    return ReportFile(path, report, report_id)
