"""The per-piece claim ledger: `pieces/<piece_id>/ledger.jsonl` (data model sections 2, 5 to 7).

Append-only. A claim's current row is the last one that nothing supersedes; a withdrawn row has
been superseded by a note that its sentence left the draft. The ledger is also what the check
gate reads (`LedgerView`): UNSUPPORTED claims, UNCHECKED claims by text, open orphans, form-limit
breaches and the head hash of the store.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Collection, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.claims.extract import ClaimDraft, extract_claims
from knowledgeharness.claims.forms import FormLimits, limit_findings
from knowledgeharness.clock import Clock
from knowledgeharness.records import ChainBreakError, JsonValue, RecordStore
from knowledgeharness.refsource import Reference
from knowledgeharness.rewrite.extract import base_key
from knowledgeharness.runtime.stores import read_data, stamp
from knowledgeharness.store import KH_SYNC_DENY_FRAGMENTS, open_run
from knowledgeharness.store.writer import RunWriter

CHECKER = f"claim-ledger {__version__}"
_CITE = re.compile(r"\[\^[^\]\s]+\]|\([^()]*(?:1[5-9]|20)\d\d[^()]*\)")
_SIMILAR = 0.6


@dataclass(frozen=True)
class OrphanProblem:
    claim_id: str
    citation_key: str
    reason: str
    claim_text: str = ""


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", _CITE.sub(" ", text).lower())


def _similar(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _words(a), _words(b), autojunk=False).ratio()


def _row_sources(row: dict[str, Any]) -> set[str]:
    ids = {c["source_id"] for c in row.get("citations", []) if c.get("source_id")}
    if ids:
        return ids
    return {base_key(c["draft_key"]) for c in row.get("citations", []) if c.get("draft_key")}


def _new_sources(claim: ClaimDraft) -> set[str]:
    ids = {c.source_key for c in claim.citations if c.source_key}
    if ids:
        return {str(i) for i in ids}
    return {base_key(c.draft_key) for c in claim.citations}


def match_claims(
    old: Sequence[dict[str, Any]], new: Sequence[ClaimDraft]
) -> tuple[dict[int, dict[str, Any]], list[OrphanProblem], list[dict[str, Any]]]:
    """Pair each earlier row with the claim of the new draft that replaces it.

    Returns `{new index: old row}`, the orphan problems (a citation key the edit removed, or a
    sentence that left the draft) and the old rows that found no sentence. Same text first, then
    the same `[n]` marker, then a similar sentence."""
    pairs: dict[int, dict[str, Any]] = {}
    used: set[int] = set()
    todo = list(old)
    for row in list(todo):
        i = next(
            (i for i, c in enumerate(new) if i not in used and c.claim_text == row["claim_text"]),
            None,
        )
        if i is not None:
            pairs[i] = row
            used.add(i)
            todo.remove(row)
    for row in list(todo):
        free = [i for i in range(len(new)) if i not in used]
        by_marker = [
            i for i in free if row.get("marker") is not None and new[i].marker == row["marker"]
        ]
        if by_marker:
            pick: int | None = by_marker[0]
        else:
            scored = [(_similar(row["claim_text"], new[i].claim_text), i) for i in free]
            best = max(scored, default=(0.0, -1))
            pick = best[1] if best[0] >= _SIMILAR else None
        if pick is not None:
            pairs[pick] = row
            used.add(pick)
            todo.remove(row)
    problems: list[OrphanProblem] = []
    for i, row in pairs.items():
        if row.get("claim_kind") == "own-argument":
            continue
        gone = _row_sources(row) - _new_sources(new[i])
        if gone:
            problems.append(
                OrphanProblem(
                    row["claim_id"],
                    str(row.get("citation_key") or ""),
                    "citation key removed from the draft",
                    row["claim_text"],
                )
            )
    for row in todo:
        if row.get("claim_kind") == "own-argument":
            continue
        problems.append(
            OrphanProblem(
                row["claim_id"],
                str(row.get("citation_key") or ""),
                "the claim's sentence no longer exists",
                row["claim_text"],
            )
        )
    return pairs, problems, todo


class ClaimLedger:
    def __init__(self, root: Path, piece_id: str, clock: Clock) -> None:
        self.root, self.piece_id, self.clock = Path(root), piece_id, clock

    @property
    def path(self) -> Path:
        return self.root / "pieces" / self.piece_id / "ledger.jsonl"

    # -- reading ------------------------------------------------------------------------------

    def records(self, kind: str | None = None) -> list[dict[str, Any]]:
        return read_data(self.path, kind) if self.path.exists() else []

    def all_rows(self) -> list[dict[str, Any]]:
        return self.records("claim_row")

    def rows(self) -> list[dict[str, Any]]:
        """The current row of each claim, in draft order; withdrawn rows are left out."""
        every = self.all_rows()
        gone = {r["supersedes"] for r in every if r.get("supersedes")}
        live = [r for r in every if r["claim_id"] not in gone and not r.get("withdrawn")]
        return sorted(live, key=lambda r: r["location"]["span"][0])

    def empty(self) -> bool:
        return not self.all_rows()

    @staticmethod
    def _label(row: dict[str, Any]) -> str:
        return str(row["claim_text"])

    def unsupported(self) -> list[str]:
        return [self._label(r) for r in self.rows() if r["status"] == "UNSUPPORTED"]

    def unchecked(self) -> list[str]:
        return [
            self._label(r)
            for r in self.rows()
            if r["status"] == "UNCHECKED" and r["claim_kind"] != "own-argument"
        ]

    def own_argument(self) -> list[str]:
        return [self._label(r) for r in self.rows() if r["claim_kind"] == "own-argument"]

    def counts(self) -> dict[str, int]:
        rows = [r for r in self.rows() if r["claim_kind"] != "own-argument"]
        return {
            s: sum(1 for r in rows if r["status"] == s)
            for s in ("SUPPORTED", "UNSUPPORTED", "UNCHECKED")
        }

    def head_hash(self) -> str:
        last = None
        for rec in RecordStore(self.path, deny_fragments=KH_SYNC_DENY_FRAGMENTS).records():
            last = rec
        return last.line_sha if last else "empty"

    def _latest_build(self) -> dict[str, Any] | None:
        builds = self.records("ledger_build")
        return builds[-1] if builds else None

    def orphan_records(self) -> list[dict[str, Any]]:
        build = self._latest_build()
        if build is None:
            return []
        cleared = {r["draft_hash"] for r in self.records("citation_orphan_cleared")}
        if build["draft_hash"] in cleared:
            return []
        return [
            r for r in self.records("citation_orphan") if r["draft_hash"] == build["draft_hash"]
        ]

    def orphans(self) -> list[str]:
        return [f"{r['claim_text']} ({r['reason']})" for r in self.orphan_records()]

    def orphans_against(
        self, draft_text: str, refs: Sequence[Reference], *, primary: Collection[str] = ()
    ) -> list[OrphanProblem]:
        """What an edited draft would orphan, reported before it reaches any gate (KH-07)."""
        return find_orphans(self.rows(), extract_claims(draft_text, refs, primary=primary))

    def limits(self) -> FormLimits | None:
        rows = self.records("form_limits")
        return FormLimits.from_dict(rows[-1]["limits"]) if rows else None

    def form_problems(self) -> list[str]:
        checks = self.records("form_check")
        if not checks:
            return []
        return [f["text"] for f in checks[-1]["findings"]]

    # -- writing ------------------------------------------------------------------------------

    @contextmanager
    def writer(self) -> Iterator[RunWriter]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            w = open_run(self.path, clock=self.clock, wait=30.0)
        except ChainBreakError as exc:
            if exc.brk.kind != "torn-tail":
                raise
            RecordStore(
                self.path, deny_fragments=KH_SYNC_DENY_FRAGMENTS, clock=self.clock.now
            ).recover()
            w = open_run(self.path, clock=self.clock, wait=30.0)
        try:
            yield w
        finally:
            w.close()

    def append_all(self, records: Sequence[dict[str, Any]], run_id: str) -> None:
        with self.writer() as w:
            for rec in records:
                data: dict[str, JsonValue] = stamp("CL", {**rec, "run_id": run_id})
                w.append(data)

    def acknowledge_orphans(self, *, owner_words: str, words_source: str) -> None:
        """The owner says the removals were meant. His words are required."""
        if not owner_words.strip():
            raise ValueError("acknowledging an orphan needs the owner's words")
        build = self._latest_build()
        if build is None:
            return
        self.append_all(
            [
                {
                    "kind": "citation_orphan_cleared",
                    "piece_id": self.piece_id,
                    "draft_hash": build["draft_hash"],
                    "owner_words": owner_words.strip(),
                    "words_source": words_source,
                }
            ],
            run_id=build["run_id"],
        )


def find_orphans(rows: Sequence[dict[str, Any]], new: Sequence[ClaimDraft]) -> list[OrphanProblem]:
    return match_claims(rows, new)[1]


def breaches(text: str, limits: FormLimits) -> list[dict[str, Any]]:
    return [
        {
            "limit": f.limit,
            "count": f.count,
            "maximum": f.maximum,
            "minimum": f.minimum,
            "text": f.text(),
        }
        for f in limit_findings(text, limits)
    ]
