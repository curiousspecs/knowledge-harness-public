# ruff: noqa: E501
"""CL stage 2: existence and metadata of each citation (KH-02, KH-05, KH-06, KH-47).

No model at any point. References come through the Reference Source port; holdings are
searched before any "not found"; two indexes are asked; a failure is UNCHECKED with its
cause; the first time an index answers "none" it is asked for a known item, and an index
that cannot return it cannot report "none".
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from knowledgeharness.citations import compare
from knowledgeharness.citations.indexes import (
    Answer,
    CrossrefIndex,
    OpenAlexIndex,
    Politeness,
    Transport,
    _is_failure,
)
from knowledgeharness.citations.model import IndexRecord, Reason
from knowledgeharness.citations.retraction import retraction_status
from knowledgeharness.clock import Clock
from knowledgeharness.refsource import (
    NOT_SEARCHED,
    HoldingsIndex,
    HoldingsResult,
    Person,
    Reference,
    ReferenceSource,
)
from knowledgeharness.textnorm import THRESHOLDS

PROBE = Reference(
    key="probe",
    item_type="article",
    title="Nanometre-scale thermometry in a living cell",
    authors=(Person("Kucsko", "Georg"),),
    year="2013",
    doi="10.1038/nature12373",
)


def _holdings_lookup(holdings: HoldingsIndex | None, ref: Reference) -> HoldingsResult:
    return holdings.lookup(ref) if holdings is not None else NOT_SEARCHED


def _probe_passed(doi_ans: Answer, title_ans: Answer) -> bool:
    return (
        doi_ans.status == "yes"
        and title_ans.status == "yes"
        and any(r.doi == PROBE.doi for r in doi_ans.records)
        and any(r.doi == PROBE.doi for r in title_ans.records)
    )


@dataclass
class _Outcome:
    index: str
    status: str  # found, none, failed
    record: IndexRecord | None = None
    cause: str | None = None
    possible: tuple[Any, ...] = ()
    reasons: list[Reason] = field(default_factory=list)


class CheckRun:
    def __init__(
        self,
        thresholds_note: str,
        now: str,
        records: list[dict[str, Any]],
        holdings_date: str | None,
    ) -> None:
        self._note, self._now, self._records, self._hdate = (
            thresholds_note,
            now,
            records,
            holdings_date,
        )

    def records(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self._records]

    def header(self) -> str:
        held = f"holdings table built {self._hdate}" if self._hdate else "holdings not searched"
        return (
            f"citation check {self._now[:10]}: indexes crossref, openalex; {held}\n"
            f"title accept >= {THRESHOLDS.accept:.2f}, possible >= {THRESHOLDS.possible:.2f} "
            f"(fixed on {THRESHOLDS.fixed_on})"
        )


class _Runner:
    def __init__(
        self,
        transport: Transport,
        holdings: HoldingsIndex | None,
        clock: Clock,
        sleep: Callable[[float], None],
        politeness: Politeness | None,
    ) -> None:
        self.indexes = {
            "crossref": CrossrefIndex(transport, clock=clock, sleep=sleep, politeness=politeness),
            "openalex": OpenAlexIndex(transport, clock=clock, sleep=sleep, politeness=politeness),
        }
        self.holdings = holdings
        self.clock = clock
        self.memo: dict[tuple[str, str, str], Answer] = {}
        self.probes: dict[str, str] = {}

    # -- lookups, with a log row each -----------------------------------------------------------

    def _ask(self, idx: str, kind: str, ref: Reference, log: list[dict[str, Any]]) -> Answer:
        client = self.indexes[idx]
        if kind == "doi":
            key = (idx, "doi", ref.doi or "")
            ans = self.memo.get(key) or client.lookup_doi(ref.doi or "")
        else:
            key = (idx, "title", f"{ref.title}|{ref.authors[0].family if ref.authors else ''}")
            ans = self.memo.get(key) or client.search_title(ref)
        self.memo[key] = ans
        self._log(log, ans, kind)
        return ans

    def _log(
        self, log: list[dict[str, Any]], ans: Answer, kind: str, cause: str | None = None
    ) -> None:
        log.append(
            {
                "index": ans.index,
                "kind": kind,
                "query": ans.query,
                "response_ref": ans.response_refs[-1] if ans.response_refs else None,
                "retrieved_at": ans.retrieved_at,
                "answered": {"yes": "yes", "none": "none", "failed": "failed"}[ans.status],
                "cause": cause or ans.cause,
            }
        )

    def _probe(self, idx: str, log: list[dict[str, Any]]) -> bool:
        if idx not in self.probes:
            client = self.indexes[idx]
            d = client.lookup_doi(PROBE.doi or "")
            t = client.search_title(PROBE)
            ok = _probe_passed(d, t)
            self.probes[idx] = "ok" if ok else "failed"
            miss = None if ok else "known item not returned"
            self._log(log, d, "probe-doi", miss if d.status != "yes" else None)
            self._log(log, t, "probe-title", miss if t.status != "yes" else None)
            if not ok and (d.status == "failed" or t.status == "failed"):
                self.probes[idx] = "failed"
        return self.probes[idx] == "ok"

    # -- one index, one reference ----------------------------------------------------------------

    def _resolve(self, idx: str, ref: Reference, log: list[dict[str, Any]]) -> _Outcome:
        out = _Outcome(idx, "none")
        ans: Answer | None = None
        doi_missing = False
        if ref.doi:
            d = self._ask(idx, "doi", ref, log)
            if _is_failure(d):
                return _Outcome(idx, "failed", cause=d.cause)
            if d.status == "yes":
                rec = d.records[0]
                if compare.doi_points_elsewhere(ref.title, rec):
                    out.reasons.append(
                        Reason(
                            "DOI POINTS ELSEWHERE", "flag", idx,
                            {"doi": ref.doi, "found_title": rec.title, "index": idx},
                            f"the DOI resolves to a different title in {idx}",
                        )
                    )  # fmt: skip
                else:
                    ans = d
            else:
                doi_missing = True
        if ans is None:
            t = self._ask(idx, "title", ref, log)
            if _is_failure(t):
                return _Outcome(idx, "failed", cause=t.cause, reasons=out.reasons)
            out.possible = t.possible
            if t.status == "yes":
                ans = t
                if doi_missing:
                    out.reasons.append(
                        Reason(
                            "DOI NOT FOUND",
                            "flag",
                            idx,
                            {"doi": ref.doi, "index": idx},
                            f"{idx} does not know this DOI",
                        )
                    )
        if ans is None:
            if not self._probe(idx, log):
                cause = f'{idx}: did not return a known item, so its "none" cannot be trusted'
                return _Outcome(idx, "failed", cause=cause, reasons=out.reasons)
            return out
        out.status, out.record = "found", ans.records[0]
        return out

    # -- one citation ------------------------------------------------------------------------------

    def check(self, ref: Reference) -> dict[str, Any]:
        holdings = _holdings_lookup(self.holdings, ref)
        log: list[dict[str, Any]] = []
        outs = [self._resolve(idx, ref, log) for idx in self.indexes]
        found = [o for o in outs if o.status == "found" and o.record is not None]
        recs = [o.record for o in found if o.record is not None]
        reasons: list[Reason] = [r for o in outs for r in o.reasons]
        for r in recs:
            reasons += compare.title_reasons(ref.title, r)
            reasons += compare.author_reasons(ref.authors, ref.et_al, r)
            reasons += compare.year_reasons(ref.year, r)
            reasons += compare.venue_reasons(ref.item_type, ref.container, r)
            if r.is_notice:
                reasons.append(
                    Reason(
                        "RETRACTION NOTICE",
                        "flag",
                        r.index,
                        {"doi": r.doi},
                        "the cited item is a retraction notice",
                    )
                )
        reasons += compare.index_disagreements(recs)
        failed = [o for o in outs if o.status == "failed"]
        if failed:
            existence = "UNCHECKED"
        elif len(found) == len(outs):
            existence = "CONFIRMED WITH DIFFERENCES" if reasons else "CONFIRMED"
        elif found:
            existence = "SINGLE INDEX ONLY"
        elif holdings.hit is not None:
            existence = "HELD ONLY"
        else:
            existence = "NOT FOUND"
            searched = (["holdings"] if holdings.searched else []) + list(self.indexes)
            reasons.append(
                Reason(
                    "NOT FOUND",
                    "flag",
                    None,
                    {"searched": searched},
                    "not in " + ", ".join(searched),
                )
            )
            for o in outs:
                for c in o.possible:
                    reasons.append(
                        Reason("POSSIBLE MATCH", "info", o.index,
                               {"title": c.title, "year": c.year, "doi": c.doi, "score": round(c.score, 3)},
                               f"{o.index} holds a similar title; not accepted")
                    )  # fmt: skip
        retr = retraction_status(recs, [o.cause or "" for o in failed], bool(ref.doi))
        flagged = (
            existence in ("NOT FOUND", "UNCHECKED", "SINGLE INDEX ONLY")
            or any(r.severity == "flag" for r in reasons)
            or retr.flagged
        )
        searched_scope = (["holdings"] if holdings.searched else []) + list(self.indexes)
        return {
            "kind": "citation_check",
            "citation_key": ref.key,
            "cited": {
                "title": ref.title,
                "authors": [{"family": p.family, "given": p.given} for p in ref.authors],
                "et_al": ref.et_al,
                "year": ref.year,
                "container": ref.container,
                "doi": ref.doi,
                "item_type": ref.item_type,
                "pages": ref.pages,
            },
            "holdings": {
                "searched": holdings.searched,
                "index_date": holdings.index_date,
                "hit": None
                if holdings.hit is None
                else {
                    "key": holdings.hit.key,
                    "title": holdings.hit.title,
                    "year": holdings.hit.year,
                    "extra": holdings.hit.extra,
                },
            },
            "lookups": log,
            "existence": existence,
            "reasons": [r.to_dict() for r in reasons],
            "index_metadata": [_metadata(r) for r in recs],
            "retraction": retr.to_dict(),
            "scope": {"searched": searched_scope, "probes": dict(self.probes)},
            "thresholds": {
                "accept": THRESHOLDS.accept,
                "possible": THRESHOLDS.possible,
                "fixed_on": THRESHOLDS.fixed_on,
            },
            "flagged": flagged,
        }


def _metadata(r: IndexRecord) -> dict[str, Any]:
    return {
        "index": r.index,
        "retrieved_at": r.retrieved_at,
        "response_ref": r.response_ref,
        "title": r.title,
        "authors": [f"{p.given} {p.family}".strip() for p in r.authors],
        "year": r.year,
        "years": list(r.years),
        "container": r.container,
        "doi": r.doi,
        "volume": r.volume,
        "issue": r.issue,
        "pages": r.pages,
    }


def run_check(
    source: ReferenceSource,
    *,
    transport: Transport,
    holdings: HoldingsIndex | None = None,
    clock: Clock,
    sleep: Callable[[float], None] = time.sleep,
    politeness: Politeness | None = None,
) -> CheckRun:
    runner = _Runner(transport, holdings, clock, sleep, politeness)
    records = [runner.check(ref) for ref in source.list_items()]
    return CheckRun("", clock.now().isoformat(), records, holdings_date(holdings, records))


def holdings_date(holdings: HoldingsIndex | None, records: list[dict[str, Any]]) -> str | None:
    for r in records:
        if r["holdings"]["searched"]:
            return str(r["holdings"]["index_date"])
    return None
