"""One piece through the stages that need no model, written to its ledger (T-KH-01, T-KH-03).

Stage 1 reads the claims; stage 2 (the citation check, increment 1) checks each cited work
against the holdings and two indexes; stage 3 finds the passage in the sidecar; the stage 4
pre-checks compare numbers, names, strength and scope. The support judge (increment 8) runs only
when one is handed in, and only in shadow: its rows change no claim's status, so no claim leaves
this function SUPPORTED. Everything is computed first and then appended in one
pass, so a run that stops partway leaves the ledger as it was.
"""

from __future__ import annotations

import hashlib
import re
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.citations.check import CheckRun, run_check
from knowledgeharness.citations.indexes import Politeness, Transport
from knowledgeharness.claims.calibrate import describe
from knowledgeharness.claims.extract import EXTRACTOR, ClaimDraft, extract_claims
from knowledgeharness.claims.forms import FormLimits
from knowledgeharness.claims.judge import Judgement, SupportJudge
from knowledgeharness.claims.ledger import (
    CHECKER,
    ClaimLedger,
    breaches,
    find_orphans,
    match_claims,
)
from knowledgeharness.claims.passage import PassageResult, locate_passage, not_checkable
from knowledgeharness.claims.prechecks import Finding, prechecks
from knowledgeharness.claims.sidecar import find_sidecar
from knowledgeharness.claims.status import decide
from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.refsource import FileLocation, HoldingsIndex, Reference, ReferenceSource
from knowledgeharness.textnorm import surname_tokens

_CITE = re.compile(r"\[\^[^\]\s]+\]|\([^()]*(?:1[5-9]|20)\d\d[^()]*\)")
_DIGITS = re.compile(r"\d+")
HEADER_JUDGE = (
    "support judgement: not run (the support judge is increment 8); no SUPPORTS is written and "
    "every located claim stays UNCHECKED; pre-check findings are listed"
)


HEADER_SHADOW = (
    "support judgement: SHADOW only (D3 is unanswered): verdicts are recorded as shadow and "
    "change no claim's status; every located claim stays UNCHECKED; pre-check findings are listed"
)
_LOCATED = ("QUOTE ON PAGE", "QUOTE NEARBY", "QUOTE ELSEWHERE")
_RANK = {"DOES NOT": 2, "CANNOT TELL": 1, "SUPPORTS": 0}


@dataclass
class PieceCheck:
    rows: list[dict[str, Any]]
    header: str
    ledger: ClaimLedger
    orphans: list[str]


class _Subset:
    """The cited entries of a reference source, so only they are looked up."""

    name = "subset"

    def __init__(self, source: ReferenceSource, keys: set[str]) -> None:
        self._source, self._keys = source, keys

    def list_items(self) -> list[Reference]:
        return [r for r in self._source.list_items() if r.key in self._keys]

    def get(self, key_or_doi: str) -> Reference | None:
        return self._source.get(key_or_doi)

    def locate(self, key: str) -> FileLocation:
        return self._source.locate(key)


def _stem(file: str | None) -> str | None:
    if not file:
        return None
    name = re.split(r"[\\/]", file.strip())[-1]
    return name[: -len(".pdf")] if name.lower().endswith(".pdf") else name.rsplit(".", 1)[0]


def _first_page(ref: Reference) -> int | None:
    m = _DIGITS.search(ref.pages or "")
    return int(m.group()) if m else None


def _known_names(ref: Reference) -> set[str]:
    return {t for a in ref.authors for t in surname_tokens(a.family)}


def _locate(
    ref: Reference,
    holdings: HoldingsIndex | None,
    sidecar_root: Path | None,
    claim: ClaimDraft,
    locator: Any,
    cache: dict[str, Any],
) -> PassageResult:
    if ref.key not in cache:
        hit = holdings.lookup(ref).hit if holdings is not None else None
        stem = _stem(hit.file) if hit is not None else None
        if stem is None:
            held = (
                "the library holds no file for this item"
                if hit is not None
                else "the work is not in the holdings"
            )
            cache[ref.key] = (None, f"no sidecar: {held}")
        else:
            found = find_sidecar(sidecar_root, stem, first_page=_first_page(ref))
            cache[ref.key] = (found.sidecar, found.problem and f"no sidecar: {found.problem}")
    sidecar, problem = cache[ref.key]
    if sidecar is None:
        return not_checkable(problem or "no sidecar")
    return locate_passage(
        sidecar, locator, claim.claim_text, claim.quotations, names=_known_names(ref)
    )


def _prechecks(claim: ClaimDraft, loc: PassageResult, ref: Reference) -> list[Finding]:
    if loc.outcome not in ("QUOTE ON PAGE", "QUOTE NEARBY", "QUOTE ELSEWHERE"):
        return []
    known = _known_names(ref) | {t for t in re.findall(r"[a-z]+", (ref.title or "").lower())}
    return prechecks(_CITE.sub(" ", claim.claim_text), loc.window_text, known_names=known)


def check_piece(
    *,
    root: Path,
    piece_id: str,
    draft_text: str,
    source: ReferenceSource,
    transport: Transport,
    clock: Clock,
    run_id: str,
    holdings: HoldingsIndex | None = None,
    sidecar_root: Path | None = None,
    limits: FormLimits | None = None,
    primary: Collection[str] = (),
    sleep: Callable[[float], None] = time.sleep,
    politeness: Politeness | None = None,
    judge: SupportJudge | None = None,
) -> PieceCheck:
    ledger = ClaimLedger(root, piece_id, clock)
    refs = source.list_items()
    by_key = {r.key: r for r in refs}
    claims = extract_claims(draft_text, refs, primary=primary)
    draft_hash = hashlib.sha256(draft_text.encode("utf-8")).hexdigest()
    now = clock.now().isoformat()

    cited = {c.source_key for cl in claims for c in cl.citations if c.source_key}
    run: CheckRun = run_check(
        _Subset(source, {str(k) for k in cited}),
        transport=transport,
        holdings=holdings,
        clock=clock,
        sleep=sleep,
        politeness=politeness,
    )
    existence = {r["citation_key"]: {**r, "cchk_id": new_id("cchk", clock)} for r in run.records()}

    pairs, _, withdrawn = match_claims(ledger.rows(), claims)
    problems = find_orphans(ledger.rows(), claims)

    out: list[dict[str, Any]] = []
    locator_rows: list[dict[str, Any]] = []
    sup_rows: list[dict[str, Any]] = []
    claim_rows: list[dict[str, Any]] = []
    sidecars: dict[str, Any] = {}
    for i, cl in enumerate(claims):
        locs: list[PassageResult | None] = []
        exs: list[dict[str, Any] | None] = []
        findings: list[Finding] = []
        judged: list[Judgement] = []
        loc_ids: list[str | None] = []
        for cite in cl.citations:
            ref = by_key.get(cite.source_key) if cite.source_key else None
            exs.append(existence.get(ref.key) if ref else None)
            if ref is None:
                locs.append(None)
                loc_ids.append(None)
                continue
            loc = _locate(ref, holdings, sidecar_root, cl, cite.locator, sidecars)
            cite_findings = _prechecks(cl, loc, ref)
            findings += cite_findings
            if judge is not None:
                passage = loc.window_text if loc.outcome in _LOCATED else ""
                judged.append(judge.judge(_CITE.sub(" ", cl.claim_text), passage, cite_findings))
            lid = new_id("cchk", clock)
            locs.append(loc)
            loc_ids.append(lid)
            locator_rows.append(
                _locator_record(lid, piece_id, cl, cite, loc, existence.get(ref.key))
            )
        dec = decide(cl.claim_kind, list(cl.citations), exs, locs, findings, cl.problems)
        sup_id = None
        if cl.citations and any(c.source_key for c in cl.citations):
            sup_id = new_id("sup", clock)
            sup_rows.append(_support_record(sup_id, piece_id, cl, loc_ids, findings, locs, judged))
        first_loc = next((loc for loc in locs if loc is not None), None)
        old_row = pairs.get(i)
        claim_rows.append(
            {
                "kind": "claim_row",
                "claim_id": new_id("claim", clock),
                "piece_id": piece_id,
                "draft_hash": draft_hash,
                "location": {"section": cl.section, "sentence": i, "span": [cl.start, cl.end]},
                "claim_text": cl.claim_text,
                "claim_kind": cl.claim_kind,
                "marker": cl.marker,
                "citation_key": cl.citation_key,
                "source_id": cl.source_key,
                "citations": [
                    {
                        "draft_key": c.draft_key,
                        "text": c.text,
                        "source_id": c.source_key,
                        "locator": c.locator.to_dict() if c.locator else None,
                    }
                    for c in cl.citations
                ],
                "locator": cl.locator.to_dict() if cl.locator else None,
                "quotations": list(cl.quotations),
                "locator_outcome": first_loc.outcome if first_loc else None,
                "found_page": first_loc.found_page if first_loc else None,
                "ocr": bool(first_loc and first_loc.ocr),
                "status": dec.status,
                "cause": dec.cause,
                "reasons": dec.reasons,
                "status_basis": {
                    "citation_check": [
                        existence[c.source_key]["cchk_id"]
                        for c in cl.citations
                        if c.source_key in existence
                    ],
                    "locator_check": [x for x in loc_ids if x],
                    "support_judgement": sup_id,
                },
                "checker": CHECKER,
                "checked_at": now,
                "extractor": f"{EXTRACTOR} {__version__}",
                "supersedes": old_row["claim_id"] if old_row else None,
                "withdrawn": False,
            }
        )
    for row in withdrawn:
        claim_rows.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "piece_id",
                        "location",
                        "claim_text",
                        "claim_kind",
                        "marker",
                        "citation_key",
                        "source_id",
                        "citations",
                        "locator",
                        "quotations",
                    )
                },
                "kind": "claim_row",
                "claim_id": new_id("claim", clock),
                "draft_hash": draft_hash,
                "locator_outcome": None,
                "found_page": None,
                "ocr": False,
                "status": row["status"],
                "cause": "the sentence is no longer in the draft",
                "reasons": [],
                "status_basis": {
                    "citation_check": [],
                    "locator_check": [],
                    "support_judgement": None,
                },
                "checker": CHECKER,
                "checked_at": now,
                "extractor": f"{EXTRACTOR} {__version__}",
                "supersedes": row["claim_id"],
                "withdrawn": True,
            }
        )

    out.append(
        {
            "kind": "ledger_build",
            "piece_id": piece_id,
            "draft_hash": draft_hash,
            "claims": len(claims),
            "built_at": now,
        }
    )
    out += list(existence.values())
    out += locator_rows + sup_rows + claim_rows
    out += [
        {
            "kind": "citation_orphan",
            "piece_id": piece_id,
            "draft_hash": draft_hash,
            "claim_id": p.claim_id,
            "citation_key": p.citation_key,
            "reason": p.reason,
            "claim_text": p.claim_text,
        }
        for p in problems
    ]
    out += _form_records(ledger, piece_id, draft_text, draft_hash, limits)
    ledger.append_all([_with_piece(r, piece_id) for r in out], run_id)
    header = "\n".join(
        [
            f"claim ledger {now[:10]}: piece {piece_id}, draft {draft_hash[:12]}, "
            f"{len(claims)} sentence(s) read",
            run.header(),
            *_judge_header(judge),
            "locator: both sidecar layouts (_extracts, _text); window: the cited page and one "
            "either side; the page cited is the printed page",
        ]
    )
    return PieceCheck(ledger.rows(), header, ledger, ledger.orphans())


def _judge_header(judge: SupportJudge | None) -> list[str]:
    if judge is None:
        return [HEADER_JUDGE]
    if judge.calibration is None or not judge.calibrated:
        return [HEADER_SHADOW, "calibration: none for this configuration; no SUPPORTS is written"]
    return [HEADER_SHADOW, *describe(judge.calibration)]


def _with_piece(rec: dict[str, Any], piece_id: str) -> dict[str, Any]:
    return {**rec, "piece_id": rec.get("piece_id", piece_id)}


def _form_records(
    ledger: ClaimLedger, piece_id: str, text: str, draft_hash: str, limits: FormLimits | None
) -> list[dict[str, Any]]:
    recs: list[dict[str, Any]] = []
    if limits is not None:
        recs.append({"kind": "form_limits", "limits": limits.to_dict()})
    active = limits or ledger.limits()
    if active is not None:
        recs.append(
            {
                "kind": "form_check",
                "draft_hash": draft_hash,
                "limits": active.to_dict(),
                "findings": breaches(text, active),
            }
        )
    return recs


def _locator_record(
    lid: str,
    piece_id: str,
    cl: ClaimDraft,
    cite: Any,
    loc: PassageResult,
    existence: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "kind": "locator_check",
        "cchk_id": lid,
        "piece_id": piece_id,
        "claim_text": cl.claim_text,
        "citation_key": cite.source_key,
        "locator": cite.locator.to_dict() if cite.locator else None,
        "existence": existence["existence"] if existence else None,
        "locator_outcome": loc.outcome,
        "method": loc.method,
        "cause": loc.cause,
        "layout": loc.layout,
        "passage": {
            "sidecar_path": loc.sidecar_path,
            "sidecar_location": loc.layout,
            "page_printed": loc.found_page,
            "page_index": loc.found_index,
            "page_map_confidence": loc.page_map,
            "ocr": loc.ocr,
        },
        "passage_text": loc.passage_text,
        "window_text": loc.window_text,
        "quote_diff": loc.quote_diff,
        "instruction_like": loc.instruction_like,
    }


def _support_record(
    sup_id: str,
    piece_id: str,
    cl: ClaimDraft,
    loc_ids: list[str | None],
    findings: list[Finding],
    locs: list[PassageResult | None],
    judged: list[Judgement] | None = None,
) -> dict[str, Any]:
    if judged:
        worst = max(judged, key=lambda j: _RANK[j.combined])
        return worst.as_record(
            sup_id=sup_id,
            claim_text=cl.claim_text,
            piece_id=piece_id,
            cchk_ids=[x for x in loc_ids if x],
            per_citation=[
                {"judge_verdict": j.judge_verdict, "combined": j.combined, "cause": j.cause}
                for j in judged
            ],
        ) | {
            "prechecks": [
                {"code": f.code, "claim_span": f.claim_span, "passage_span": f.passage_span}
                for f in findings
            ]
        }
    located = any(loc is not None and loc.found_index is not None for loc in locs)
    return {
        "kind": "support_judgement",
        "sup_id": sup_id,
        "piece_id": piece_id,
        "claim_text": cl.claim_text,
        "cchk_ids": [x for x in loc_ids if x],
        "prechecks": [
            {"code": f.code, "claim_span": f.claim_span, "passage_span": f.passage_span}
            for f in findings
        ],
        "judge_verdict": "NOT CALLED",
        "judge_sentence": None,
        "sentence_verbatim": None,
        "combined": "CANNOT TELL",
        "cause": "NO JUDGE IN THIS BUILD" if located else "NO PASSAGE",
        "config_hash": None,
        "calibration_id": None,
        "written_as": "verdict",
        "owner_ruling": None,
        "spend_id": None,
    }
