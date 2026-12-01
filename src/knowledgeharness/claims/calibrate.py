"""The calibration run of data model section 7 (KH-04, test plan section 5).

The threshold is chosen once, on a development half; every printed rate comes from the held-out
half. Sensitivity is the share of not-SUPPORTS pairs the judge flagged DOES NOT; the false-alarm
rate is the share of SUPPORTS pairs it flagged DOES NOT; an abstention is counted in its own
rate and is neither a catch nor a false alarm (test plan section 5), so a plant the judge
abstained on stays in sensitivity's denominator. Each rate carries its counts and an exact 95%
interval. No owner ruling on D3 exists, so a run never passes: every verdict stays `shadow`.
"""

from __future__ import annotations

import hashlib
import itertools
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from knowledgeharness.claims.judge import JudgeConfig
from knowledgeharness.clock import Clock
from knowledgeharness.ids import new_id
from knowledgeharness.runtime.profile import InstallationProfile
from knowledgeharness.runtime.stores import append_record, read_data, stamp
from knowledgeharness.scoring import Rate

MIN_PAIRS = 40  # KH-04: at least 40 labelled claim-passage pairs
THRESHOLD_REF = "D3 unanswered: shadow only; no owner ruling sets a floor"
THRESHOLD_RULE = (
    "the score cut that maximises sensitivity minus false-alarm rate on the development half "
    "(midpoint between neighbouring scores; the lowest cut on a tie)"
)
LABELS = ("SUPPORTS", "DOES NOT", "CANNOT TELL")


@dataclass(frozen=True)
class Pair:
    pair_id: str
    claim: str
    passage: str
    label: str  # SUPPORTS, DOES NOT or CANNOT TELL
    reason: str | None  # OVERSTATES, WRONG NUMBER, WRONG DIRECTION, NOT IN PASSAGE, ...

    def __post_init__(self) -> None:
        if self.label not in LABELS:
            raise ValueError(f"pair {self.pair_id}: label {self.label!r} is not one of {LABELS}")


@dataclass(frozen=True)
class RawJudgement:
    """What the judge model said about one pair, before any threshold or combination rule."""

    score: float | None  # support score in [0, 1], for a model that scores
    sentence: str
    abstain: str | None  # why there is no usable answer
    verdict: str | None = None  # for a model that answers in words
    spend_id: str | None = None


Scorer = Callable[[Pair], RawJudgement]


def _calibration_id(clock: Clock) -> str:
    """`cal-` and the 26-character sortable body every record id has (data model section 1)."""
    return "cal-" + new_id("step", clock).split("-", 1)[1]


def _digest(pair: Pair) -> str:
    return hashlib.sha256(pair.pair_id.encode("utf-8")).hexdigest()


def split_halves(pairs: Sequence[Pair]) -> tuple[list[Pair], list[Pair]]:
    """Development and held-out halves: deterministic, stratified by label and reason, disjoint.
    A pair's half depends only on its id and its stratum, never on the order it arrives in."""
    strata: dict[tuple[str, str | None], list[Pair]] = {}
    for p in pairs:
        strata.setdefault((p.label, p.reason), []).append(p)
    dev: list[Pair] = []
    held: list[Pair] = []
    for i, key in enumerate(sorted(strata, key=lambda k: (k[0], k[1] or ""))):
        for j, p in enumerate(sorted(strata[key], key=_digest)):
            (dev if (i + j) % 2 == 0 else held).append(p)
    return dev, held


def _flagged(score: float, threshold: float) -> bool:
    return score < threshold


def choose_threshold(scored: Sequence[tuple[Pair, float]]) -> float:
    """Fix the cut on development pairs that were scored."""
    if not scored:
        raise ValueError("no development pair was scored: no threshold can be fixed")
    pos = [s for p, s in scored if p.label != "SUPPORTS"]
    neg = [s for p, s in scored if p.label == "SUPPORTS"]
    values = sorted({s for _p, s in scored})
    if len(values) == 1:
        return values[0]
    cuts = [(a + b) / 2 for a, b in itertools.pairwise(values)]
    best, best_j = cuts[0], float("-inf")
    for t in cuts:
        sens = sum(_flagged(s, t) for s in pos) / len(pos) if pos else 0.0
        fa = sum(_flagged(s, t) for s in neg) / len(neg) if neg else 0.0
        if sens - fa > best_j + 1e-12:
            best, best_j = t, sens - fa
    return best


def _rate(r: Rate) -> dict[str, Any]:
    return {
        "caught": r.caught,
        "of": r.of,
        "rate": (r.caught / r.of) if r.of else 0.0,
        "ci95_low": r.low,
        "ci95_high": r.high,
    }


def set_hash(pairs: Sequence[Pair]) -> str:
    body = [
        [p.pair_id, p.claim, p.passage, p.label, p.reason]
        for p in sorted(pairs, key=lambda p: p.pair_id)
    ]
    return hashlib.sha256(json.dumps(body, ensure_ascii=False).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CalibrationRun:
    data: dict[str, Any]

    @property
    def calibration_id(self) -> str:
        return str(self.data["calibration_id"])

    @property
    def config_hash(self) -> str:
        return str(self.data["config_hash"])

    @property
    def threshold(self) -> float:
        return float(self.data["threshold"])

    @property
    def passes(self) -> bool:
        return self.data.get("passes") == "yes"

    def as_record(self) -> dict[str, Any]:
        return dict(self.data)

    @classmethod
    def for_tests(
        cls, *, config_hash: str, threshold: float, calibration_id: str
    ) -> CalibrationRun:
        return cls(
            {
                "kind": "calibration_run",
                "calibration_id": calibration_id,
                "config_hash": config_hash,
                "threshold": threshold,
                "passes": "no",
            }
        )


def calibrate(
    pairs: Sequence[Pair],
    scorer: Scorer,
    *,
    config: JudgeConfig,
    set_id: str,
    set_date: str,
    set_licence: str,
    clock: Clock,
    extra: Mapping[str, Any] | None = None,
) -> CalibrationRun:
    if len(pairs) < MIN_PAIRS:
        raise ValueError(f"a calibration set needs at least {MIN_PAIRS} pairs, got {len(pairs)}")
    ids = [p.pair_id for p in pairs]
    if len(set(ids)) != len(ids):
        raise ValueError("pair ids must be unique")
    dev, held = split_halves(pairs)
    dev_scored = [(p, r.score) for p in dev if (r := scorer(p)).score is not None]
    threshold = choose_threshold([(p, s) for p, s in dev_scored if s is not None])
    pos = [p for p in held if p.label != "SUPPORTS"]
    neg = [p for p in held if p.label == "SUPPORTS"]
    outcome: dict[str, str] = {}
    for p in held:
        raw = scorer(p)
        if raw.score is None:
            outcome[p.pair_id] = "CANNOT TELL"
        else:
            outcome[p.pair_id] = "DOES NOT" if _flagged(raw.score, threshold) else "SUPPORTS"

    def caught(group: Sequence[Pair]) -> Rate:
        return Rate(sum(outcome[p.pair_id] == "DOES NOT" for p in group), len(group))

    reasons = sorted({p.reason for p in pos if p.reason})
    by_reason = {r: _rate(caught([p for p in pos if p.reason == r])) for r in reasons}
    data: dict[str, Any] = {
        "kind": "calibration_run",
        "calibration_id": _calibration_id(clock),
        "config_hash": config.hash(),
        "judge": config.as_data(),
        "set_id": set_id,
        "set_hash": set_hash(pairs),
        "set_date": set_date,
        "set_licence": set_licence,
        "n_pos": sum(p.label != "SUPPORTS" for p in pairs),
        "n_neg": sum(p.label == "SUPPORTS" for p in pairs),
        "n_overstates": sum(p.reason == "OVERSTATES" for p in pairs),
        "dev_n": len(dev),
        "heldout_n": len(held),
        "heldout_pos": len(pos),
        "heldout_neg": len(neg),
        "threshold": threshold,
        "threshold_rule": THRESHOLD_RULE,
        "sensitivity": _rate(caught(pos)),
        "sensitivity_overstates": by_reason.get("OVERSTATES")
        or _rate(Rate(0, sum(p.reason == "OVERSTATES" for p in pos))),
        "false_alarm": _rate(caught(neg)),
        "abstention": _rate(Rate(sum(v == "CANNOT TELL" for v in outcome.values()), len(outcome))),
        "by_reason": by_reason,
        "threshold_ref": THRESHOLD_REF,
        "passes": "no",
        "label_agreement": None,
    }
    data.update(extra or {})
    return CalibrationRun(data)


def describe(run: CalibrationRun) -> list[str]:
    """The calibration row printed at the top of every report (data model section 7)."""
    d = run.data
    if "set_id" not in d:
        return [f"calibration {d['calibration_id']}: config {d['config_hash'][:12]} (no rates)"]

    def r(name: str) -> str:
        x = d[name]
        if not x["of"]:
            return "not checked"
        return f"{x['caught']}/{x['of']} (95% CI {x['ci95_low']:.2f} to {x['ci95_high']:.2f})"

    return [
        f"calibration {d['calibration_id']}: config {d['config_hash'][:12]}, set {d['set_id']} "
        f"({d['n_pos']} not-supported, {d['n_neg']} supported; licence {d['set_licence']}; "
        f"{d['set_date']}), threshold {d['threshold']:.3f} fixed on {d['dev_n']} development "
        f"pairs, rates from {d['heldout_n']} held-out pairs",
        f"  sensitivity {r('sensitivity')}; on overstatements {r('sensitivity_overstates')}; "
        f"false alarms {r('false_alarm')}; abstentions {r('abstention')}",
        f"  passes: {d['passes']} ({d['threshold_ref']})",
    ]


def _same_config(recorded: str, current: str) -> bool:
    return recorded == current


class CalibrationStore:
    """`calibration.jsonl` under the data root: one record per calibration run."""

    def __init__(self, profile: InstallationProfile, clock: Clock) -> None:
        self._clock = clock
        self.path = profile.path("calibration.jsonl")

    def append(self, run: CalibrationRun) -> None:
        append_record(self.path, stamp("CL", {**run.data, "run_id": None}), clock=self._clock)

    def latest(self, config_hash: str) -> CalibrationRun | None:
        """The newest run for exactly this configuration; a run for another is not returned."""
        found: CalibrationRun | None = None
        for rec in read_data(self.path, "calibration_run"):
            if _same_config(rec["config_hash"], config_hash):
                found = CalibrationRun(rec)
        return found
