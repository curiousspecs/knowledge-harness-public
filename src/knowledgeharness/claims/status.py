"""The status of a claim from what the stages found (data model section 5).

UNSUPPORTED: no source, a source found nowhere, a passage that is not in the source, a page outside
it, a quotation that differs from it. SUPPORTED needs a support judgement under a passing
calibration or the owner's ruling, and neither exists in this build, so no claim reaches it here.
Everything else is UNCHECKED with its cause. A failed lookup is never a pass and never a fail.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from knowledgeharness.claims.cites import Cite
from knowledgeharness.claims.passage import PassageResult
from knowledgeharness.claims.prechecks import Finding

NOT_JUDGED = "located; support not judged (the support judge is not in this build)"


@dataclass(frozen=True)
class Decision:
    status: str
    cause: str
    reasons: list[str] = field(default_factory=list)


def _worst(items: list[Decision]) -> Decision:
    for status in ("UNSUPPORTED", "UNCHECKED"):
        hit = [d for d in items if d.status == status]
        if hit:
            return Decision(
                status,
                "; ".join(dict.fromkeys(d.cause for d in hit if d.cause)),
                [r for d in items for r in d.reasons],
            )
    return items[0]


def _lookup_causes(existence: dict[str, Any]) -> str:
    causes = sorted({lk["cause"] for lk in existence.get("lookups", []) if lk.get("cause")})
    return "; ".join(causes) or "an index did not answer"


def existence_decision(cite: Cite, existence: dict[str, Any] | None) -> Decision | None:
    """A decision from the source's existence alone, or None to go on to the locator."""
    if existence is None:
        return Decision("UNCHECKED", "existence not checked: no citation check ran")
    kind = existence["existence"]
    if kind == "UNCHECKED":
        return Decision("UNCHECKED", f"existence UNCHECKED: {_lookup_causes(existence)}")
    if kind == "NOT FOUND":
        scope = ", ".join(existence.get("scope", {}).get("searched", []))
        return Decision(
            "UNSUPPORTED",
            f"source NOT FOUND (searched {scope}); a book or an older work may be missing from "
            "the indexes, so the owner confirms",
        )
    return None


def locator_decision(loc: PassageResult | None, cite: Cite) -> Decision:
    if loc is None:
        return Decision("UNCHECKED", "locator not run")
    cited = loc.cited_page or (cite.locator.value if cite.locator else "?")
    out = loc.outcome
    if out == "LOCATOR NOT CHECKABLE":
        return Decision("UNCHECKED", f"LOCATOR NOT CHECKABLE: {loc.cause}")
    if out == "PAGE OUT OF RANGE":
        return Decision("UNSUPPORTED", f"PAGE OUT OF RANGE: {loc.cause}")
    if out in ("QUOTE NOT FOUND", "NO MATCHING PASSAGE ON PAGE"):
        if loc.ocr:
            return Decision("UNCHECKED", loc.cause or "NOT FOUND ON AN OCR PAGE")
        what = "the quotation" if out == "QUOTE NOT FOUND" else "the passage"
        return Decision("UNSUPPORTED", f"{what} is not in the cited source ({out})")
    if loc.differs:
        shown = ", ".join(
            f"{d['cited'] or '(nothing)'} for {d['source'] or '(nothing)'}" for d in loc.quote_diff
        )
        return Decision(
            "UNSUPPORTED",
            f"QUOTATION DIFFERS FROM THE SOURCE on page {loc.found_page}: {shown}",
            ["QUOTATION DIFFERS"],
        )
    if out == "QUOTE ELSEWHERE":
        return Decision(
            "UNCHECKED",
            f"WRONG PAGE: found on page {loc.found_page}, cited page {cited}",
            ["WRONG PAGE"],
        )
    if out == "QUOTE NEARBY":
        return Decision(
            "UNCHECKED",
            f"NEARBY: found on page {loc.found_page}, cited page {cited}",
            ["PAGE OFF BY ONE"],
        )
    return Decision("UNCHECKED", NOT_JUDGED)


def cite_decision(
    cite: Cite, existence: dict[str, Any] | None, loc: PassageResult | None
) -> Decision:
    if cite.source_key is None:
        why = cite.problems[0] if cite.problems else "the citation names no source"
        status = "UNCHECKED" if why.startswith("more than one") else "UNSUPPORTED"
        return Decision(status, why)
    early = existence_decision(cite, existence)
    if early is not None:
        return early
    d = locator_decision(loc, cite)
    reasons = list(d.reasons)
    if existence and existence.get("flagged"):
        codes = sorted({r["code"] for r in existence["reasons"] if r["severity"] == "flag"})
        if codes:
            reasons.append("citation metadata: " + ", ".join(codes))
    return Decision(d.status, d.cause, reasons)


def decide(
    claim_kind: str,
    cites: list[Cite],
    existence: list[dict[str, Any] | None],
    locs: list[PassageResult | None],
    findings: list[Finding],
    problems: tuple[str, ...],
) -> Decision:
    if claim_kind == "own-argument":
        return Decision("UNCHECKED", "OWN ARGUMENT: listed, not checked")
    if not cites:
        return Decision("UNSUPPORTED", "NO CITATION: a factual claim with no source")
    parts = [cite_decision(c, e, loc_) for c, e, loc_ in zip(cites, existence, locs, strict=True)]
    d = _worst(parts)
    reasons = list(d.reasons)
    if any(loc_ is not None and loc_.instruction_like for loc_ in locs):
        reasons.append("passage addresses the checker: reported as content, nothing followed")
    reasons += [f"{f.code}: {f.claim_span}" for f in findings]
    cause = d.cause
    for p in problems:
        if "locator in the work" in p and d.status == "UNCHECKED":
            cause = f"{p}; {cause}" if cause else p
    return Decision(d.status, cause, reasons)
