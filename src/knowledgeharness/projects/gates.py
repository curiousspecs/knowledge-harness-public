"""Gates (GR): a named sign-off point on a piece, recorded in `gates.jsonl` (data model s9).

An owner gate passes only with the owner's own words and where they came from. A check gate is
decided by the harness from the claim ledger and is refused while any claim is UNSUPPORTED, or
when no ledger is supplied. Advancing a piece past a gate needs a passing record for each
required gate up to and including it; a refused advance is recorded with the missing gates named.

Programme gates G1 to G5 are the research programme's to define: the harness requires only G1 and
G4 (KH-42) and records the rest. Piece gates follow D1's default until the owner answers: only the
evidence check is required; the release word can be recorded and is required only when the
register is built with it in `required_piece_gates`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from knowledgeharness.ids import new_id
from knowledgeharness.projects.context import PfContext

STORE = "gates.jsonl"
OWNER, CHECK = "owner", "check"
DECISIONS = ("PASSED", "REFUSED", "WAIVED")
ORDER: dict[str, tuple[str, ...]] = {
    "programme": ("G1", "G2", "G3", "G4", "G5"),
    "piece": ("plan", "evidence-check", "ready-to-read", "release"),
}
TYPES: dict[str, dict[str, str]] = {
    "programme": dict.fromkeys(ORDER["programme"], OWNER),
    "piece": {"plan": OWNER, "evidence-check": CHECK, "ready-to-read": OWNER, "release": OWNER},
}
PROGRAMME_REQUIRED = ("G1", "G4")
PIECE_REQUIRED = ("evidence-check",)  # D1 default; "release" joins once the owner answers
_SOURCE = re.compile(r"^(todo-answer:\S+|whatsapp:\S+|mail:\S+|chat:\d{4}-\d{2}-\d{2})$")


class GateRefused(ValueError):
    """The gate record cannot be written."""


class LedgerView(Protocol):
    """What the check gate reads from a claim ledger (increment 4 supplies the real one)."""

    def counts(self) -> dict[str, int]: ...
    def unsupported(self) -> list[str]: ...
    def unchecked(self) -> list[str]: ...
    def head_hash(self) -> str: ...


def _optional(ledger: object, name: str) -> list[str]:
    """What a ledger that has it says about `name` (orphaned claims, form-limit breaches)."""
    fn = getattr(ledger, name, None)
    return list(fn()) if callable(fn) else []


class LedgerStub:
    """A fixed ledger for tests and for callers that have only the lists."""

    def __init__(
        self, unsupported: Sequence[str] = (), unchecked: Sequence[str] = (), head: str = "stub"
    ) -> None:
        self._unsupported = list(unsupported)
        self._unchecked = list(unchecked)
        self._head = head

    def counts(self) -> dict[str, int]:
        return {"UNSUPPORTED": len(self._unsupported), "UNCHECKED": len(self._unchecked)}

    def unsupported(self) -> list[str]:
        return list(self._unsupported)

    def unchecked(self) -> list[str]:
        return list(self._unchecked)

    def head_hash(self) -> str:
        return self._head


@dataclass(frozen=True)
class AdvanceResult:
    ok: bool
    missing: list[str]
    reason: str


@dataclass(frozen=True)
class CheckDecision:
    gate_id: str
    decision: str
    refusal_reason: str


def _satisfied(rec: dict[str, Any] | None, gate_type: str) -> bool:
    """A passing record: PASSED or WAIVED, and for an owner gate his words and their source."""
    if rec is None or rec.get("decision") not in ("PASSED", "WAIVED"):
        return False
    if gate_type == OWNER:
        return bool(str(rec.get("owner_words") or "").strip()) and bool(
            _SOURCE.match(str(rec.get("words_source") or ""))
        )
    return True


def required_before(scheme: str, past: str, piece_required: Sequence[str]) -> list[str]:
    if scheme not in ORDER:
        raise ValueError(f"unknown gate scheme {scheme!r}; schemes are {sorted(ORDER)}")
    if past not in ORDER[scheme]:
        raise ValueError(f"unknown {scheme} gate {past!r}; gates are {ORDER[scheme]}")
    required = PROGRAMME_REQUIRED if scheme == "programme" else tuple(piece_required)
    cut = ORDER[scheme].index(past)
    return [g for g in required if ORDER[scheme].index(g) <= cut]


class GateRegister:
    def __init__(
        self,
        ctx: PfContext,
        *,
        resolver: Callable[[str], str | None] | None = None,
        required_piece_gates: Sequence[str] = PIECE_REQUIRED,
    ) -> None:
        self.ctx = ctx
        self._resolver = resolver
        self._piece_required = tuple(required_piece_gates)

    def _gates(self, piece_id: str | None = None) -> list[dict[str, Any]]:
        rows = self.ctx.rows(STORE, "gate")
        return [r for r in rows if piece_id is None or r["piece_id"] == piece_id]

    def _latest(self, piece_id: str, gate: str) -> dict[str, Any] | None:
        rows = [r for r in self._gates(piece_id) if r["gate_name"] == gate]
        return rows[-1] if rows else None

    def record(
        self,
        piece_id: str,
        scheme: str,
        gate_name: str,
        decision: str,
        *,
        owner_words: str | None,
        words_source: str,
        supersedes: str | None = None,
    ) -> str:
        """An owner's decision at a gate, in his words. Refused without them."""
        kinds = TYPES.get(scheme)
        if kinds is None or gate_name not in kinds:
            raise GateRefused(f"{scheme!r} has no gate {gate_name!r}")
        if kinds[gate_name] != OWNER:
            raise GateRefused(f"{gate_name} is a check gate: the harness decides it (decide_check)")
        if decision not in DECISIONS:
            raise GateRefused(f"decision {decision!r} is not one of {DECISIONS}")
        words = (owner_words or "").strip()
        if not words:
            raise GateRefused(f"{gate_name} needs owner_words: only the owner's words pass it")
        if not _SOURCE.match(words_source or ""):
            raise GateRefused(
                f"words_source {words_source!r} must be todo-answer:<id>, whatsapp:<id>, "
                "mail:<id> or chat:<date>"
            )
        strength = "attested"
        if not words_source.startswith("chat:") and self._resolver is not None:
            text = self._resolver(words_source)
            if text is not None:
                if " ".join(words.split()) not in " ".join(text.split()):
                    raise GateRefused(f"owner_words are not in the source {words_source}")
                strength = "resolved"
        gate_id = new_id("gate", self.ctx.clock)
        self.ctx.append(
            STORE,
            "GR",
            {
                "kind": "gate",
                "gate_id": gate_id,
                "piece_id": piece_id,
                "scheme": scheme,
                "gate_name": gate_name,
                "gate_type": OWNER,
                "decision": decision,
                "owner_words": words,
                "words_source": words_source,
                "words_source_strength": strength,
                "preconditions": [],
                "evidence": [],
                "refusal_reason": None,
                "supersedes": supersedes,
                "recorded_at": self.ctx.clock.now().isoformat(),
            },
        )
        return gate_id

    def decide_check(
        self,
        piece_id: str,
        ledger: LedgerView | None,
        *,
        gate_name: str = "evidence-check",
        scheme: str = "piece",
    ) -> CheckDecision:
        """The check gate, decided from the ledger: refused while any claim is UNSUPPORTED, and
        when there is no ledger to read. Claims still UNCHECKED are listed in the record."""
        pre: list[dict[str, Any]]
        empty = getattr(ledger, "empty", None)
        if ledger is None or (callable(empty) and empty()):
            decision, reason = "REFUSED", "not checked: no ledger supplied for this piece"
            pre = [
                {
                    "check": "no UNSUPPORTED claim",
                    "query": "claim ledger",
                    "records_cited": [],
                    "result": reason,
                }
            ]
            ledger = None
        else:
            bad = ledger.unsupported()
            orphans = _optional(ledger, "orphans")
            form = _optional(ledger, "form_problems")
            decision = "REFUSED" if bad or orphans or form else "PASSED"
            parts = []
            if bad:
                parts.append(f"UNSUPPORTED claims: {', '.join(bad)}")
            if orphans:
                parts.append(f"orphaned by an edit: {'; '.join(orphans)}")
            if form:
                parts.append(f"form limits: {'; '.join(form)}")
            reason = " | ".join(parts)
            pre = [
                {
                    "check": "no UNSUPPORTED claim, no orphaned claim, form limits kept",
                    "query": "claim ledger",
                    "records_cited": [ledger.head_hash()],
                    "result": decision,
                    "counts": ledger.counts(),
                    "unsupported": bad,
                    "unchecked": ledger.unchecked(),
                    "orphans": orphans,
                    "form_problems": form,
                }
            ]
        gate_id = new_id("gate", self.ctx.clock)
        self.ctx.append(
            STORE,
            "GR",
            {
                "kind": "gate",
                "gate_id": gate_id,
                "piece_id": piece_id,
                "scheme": scheme,
                "gate_name": gate_name,
                "gate_type": CHECK,
                "decision": decision,
                "owner_words": None,
                "words_source": None,
                "words_source_strength": None,
                "preconditions": pre,
                "evidence": [ledger.head_hash()] if ledger else [],
                "refusal_reason": reason or None,
                "supersedes": None,
                "recorded_at": self.ctx.clock.now().isoformat(),
            },
        )
        return CheckDecision(gate_id, decision, reason)

    def advance(self, piece_id: str, scheme: str, *, past: str) -> AdvanceResult:
        """May the piece move past `past`? Recorded either way; a refusal names what is missing."""
        needed = required_before(scheme, past, self._piece_required)
        missing = [g for g in needed if not _satisfied(self._latest(piece_id, g), TYPES[scheme][g])]
        ok = not missing
        reason = "" if ok else f"missing gate(s) before {past}: {', '.join(missing)}"
        self.ctx.append(
            STORE,
            "GR",
            {
                "kind": "advance",
                "piece_id": piece_id,
                "scheme": scheme,
                "past": past,
                "outcome": "ADVANCED" if ok else "REFUSED",
                "missing": missing,
                "refusal_reason": reason or None,
            },
        )
        return AdvanceResult(ok, missing, reason)

    def owner_name_lines(self, since: datetime) -> list[str]:
        """Owner-gate records since `since`, for the briefing's "gates in the owner's name"
        section; words that were only attested are marked so a mistaken one is seen."""
        lines = []
        for rec in self._gates():
            if rec["gate_type"] != OWNER:
                continue
            if datetime.fromisoformat(str(rec["recorded_at"])) < since:
                continue
            lines.append(
                f"{rec['piece_id']} {rec['gate_name']} {rec['decision']} "
                f'({rec["words_source_strength"]}, {rec["words_source"]}): "{rec["owner_words"]}"'
            )
        return lines
