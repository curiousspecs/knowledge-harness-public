"""The rulings register (GR, KH-48): the owner's rulings and dated facts, each with its source and
date, superseding by reference. A statement that contradicts a live ruling is blocked and the
ruling is cited.

How a contradiction is found: the statement and each ruling are reduced to their date-free
wording (the "frame") and their dates. A statement whose frame equals the frame of a ruling, or
of any ruling it was superseded by, must carry the dates of the live ruling at the end of that
chain; a statement with other dates is blocked. This reads dates only; it does not judge meaning,
so a statement worded differently from every ruling is not caught (see docs/26 D1 and the pull
request, Not verified).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from knowledgeharness.ids import new_id
from knowledgeharness.projects.context import PfContext
from knowledgeharness.projects.project import Project

STORE = "rulings.jsonl"
_MONTHS = [
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
]  # fmt: skip
_MONTH = (
    "("
    + "|".join(
        [*_MONTHS, "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sept?", "oct", "nov", "dec"]
    )
    + ")"
)
_DATE = re.compile(
    rf"(?P<dmy>\b(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m1>{_MONTH})\.?,?\s+(?P<y1>\d{{4}})\b)"
    rf"|(?P<mdy>\b(?P<m2>{_MONTH})\.?\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<y2>\d{{4}})\b)"
    r"|(?P<iso>\b(?P<y3>\d{4})-(?P<m3>\d{2})-(?P<d3>\d{2})\b)",
    re.I,
)


def _month(name: str) -> int:
    key = name.casefold()[:3]
    return [m[:3] for m in _MONTHS].index(key) + 1


def _find_dates(text: str) -> list[tuple[int, int, date]]:
    found: list[tuple[int, int, date]] = []
    for m in _DATE.finditer(text):
        try:
            if m.group("dmy"):
                day = date(int(m.group("y1")), _month(m.group("m1")), int(m.group("d1")))
            elif m.group("mdy"):
                day = date(int(m.group("y2")), _month(m.group("m2")), int(m.group("d2")))
            else:
                day = date(int(m.group("y3")), int(m.group("m3")), int(m.group("d3")))
        except ValueError:
            continue
        found.append((m.start(), m.end(), day))
    return found


def extract_dates(text: str) -> list[date]:
    return [d for _s, _e, d in _find_dates(text)]


def frame(text: str) -> str:
    """The statement with its dates taken out, in a form comparable across wordings."""
    stripped = text
    for start, end, _d in reversed(_find_dates(text)):
        stripped = stripped[:start] + " " + stripped[end:]
    stripped = re.sub(r"[^\w\s]", " ", stripped.casefold())
    return " ".join(stripped.split())


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    ruling_id: str | None = None
    ref: str | None = None
    reason: str = ""


@dataclass(frozen=True)
class ImportResult:
    added: int
    skipped: int


def _contradiction(
    statement: str, rulings: list[dict[str, Any]], today: date
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """(the ruling matched by wording, the live ruling it must agree with) or None."""
    s_dates = set(extract_dates(statement))
    if not s_dates:
        return None
    s_frame = frame(statement)
    by_ref = {str(r["ref"]): r for r in rulings}
    successor: dict[str, str] = {}
    for r in rulings:
        if r.get("supersedes_ref"):
            successor[str(r["supersedes_ref"])] = str(r["ref"])
        if r.get("superseded_by_ref"):
            successor[str(r["ref"])] = str(r["superseded_by_ref"])
    for r in rulings:
        if frame(str(r["statement"])) != s_frame or not extract_dates(str(r["statement"])):
            continue
        head = r
        seen = {str(r["ref"])}
        while str(head["ref"]) in successor and successor[str(head["ref"])] in by_ref:
            nxt = by_ref[successor[str(head["ref"])]]
            if str(nxt["ref"]) in seen:
                break
            seen.add(str(nxt["ref"]))
            head = nxt
        expires = head.get("expires")
        if expires and date.fromisoformat(str(expires)) < today:
            continue
        if set(extract_dates(str(head["statement"]))) != s_dates:
            return r, head
    return None


class RulingRegister:
    def __init__(self, ctx: PfContext) -> None:
        self.ctx = ctx

    def _rows(self) -> list[dict[str, Any]]:
        return self.ctx.rows(STORE, "ruling")

    def _append(self, data: dict[str, Any], rul_id: str | None = None) -> str:
        rul_id = rul_id or new_id("rul", self.ctx.clock)
        self.ctx.append(STORE, "GR", {"kind": "ruling", "rul_id": rul_id, **data})
        return rul_id

    def add(
        self,
        *,
        statement: str,
        owner_words: str,
        source: str,
        effective: date,
        subject: str | None = None,
        value: str | None = None,
        supersedes: str | None = None,
        expires: date | None = None,
        ref: str | None = None,
    ) -> str:
        """A ruling the owner gave. His words and the source are required (data model s9)."""
        if not owner_words.strip():
            raise ValueError("owner_words is required: a ruling is recorded in the owner's words")
        if not source.strip():
            raise ValueError("source is required: file and line, message id, or chat date")
        rows = self._rows()
        prior: dict[str, Any] | None = None
        if supersedes:
            prior = next((r for r in rows if supersedes in (r["rul_id"], r["ref"])), None)
            if prior is None:
                raise ValueError(f"no ruling {supersedes!r} to supersede")
        rul_id = new_id("rul", self.ctx.clock)
        return self._append(
            {
                "ref": ref or rul_id,
                "subject": subject,
                "statement": statement.strip(),
                "value": value,
                "owner_words": owner_words,
                "source": source,
                "effective": effective.isoformat(),
                "supersedes": prior["rul_id"] if prior else None,
                "supersedes_ref": prior["ref"] if prior else None,
                "superseded_by_ref": None,
                "expires": expires.isoformat() if expires else None,
                "imported_from": None,
            },
            rul_id,
        )

    def import_items(self, project: Project) -> ImportResult:
        """Rulings from a project's `rulings/` items, once: an item already imported (by its id)
        is skipped. The owner's words are not in those files, so none are recorded."""
        have = {str(r["ref"]): r for r in self._rows()}
        added = skipped = 0
        items = sorted(project.items_of("ruling"), key=lambda i: (str(i.fields["date"]), i.id))
        for item in items:
            if item.id in have:
                skipped += 1
                continue
            prior = have.get(str(item.fields.get("supersedes") or ""))
            body = " ".join(item.body.split())
            rul_id = self._append(
                {
                    "ref": item.id,
                    "subject": None,
                    "statement": body,
                    "value": None,
                    "owner_words": None,
                    "source": str(item.fields["source"]),
                    "effective": str(item.fields["date"]),
                    "supersedes": prior["rul_id"] if prior else None,
                    "supersedes_ref": str(item.fields.get("supersedes") or "") or None,
                    "superseded_by_ref": str(item.fields.get("superseded_by") or "") or None,
                    "expires": str(item.fields.get("expires") or "") or None,
                    "imported_from": f"{project.id}/{item.rel}:1",
                }
            )
            have[item.id] = {"ref": item.id, "rul_id": rul_id}
            added += 1
        return ImportResult(added, skipped)

    def check(self, statement: str, today: date) -> Verdict:
        """Allowed, or blocked with the live ruling cited (and a `ruling_block` record)."""
        hit = _contradiction(statement, self._rows(), today)
        if hit is None:
            return Verdict(True)
        matched, head = hit
        reason = (
            f"contradicts ruling {head['ref']} ({head['effective']}, {head['source']}): "
            f"{head['statement']}"
        )
        self.ctx.append(
            STORE,
            "GR",
            {
                "kind": "ruling_block",
                "statement": statement,
                "ruling_id": head["rul_id"],
                "ruling_ref": head["ref"],
                "matched_ref": matched["ref"],
                "reason": reason,
            },
        )
        return Verdict(False, str(head["rul_id"]), str(head["ref"]), reason)
