"""CL stage 4, the judge half (KH-04, KH-05; fault F8): one model question per claim-passage
pair, through the gateway, wrapped in code that does not trust the answer.

The model answers a JSON prompt with JSON: `sentence` (the passage text it relied on) and
either `verdict` (SUPPORTS / DOES NOT / CANNOT TELL) or `score` (support in [0, 1]); a score is
turned into a verdict by the threshold fixed in the calibration run for this exact
configuration. Rules, in order:
- no located passage: CANNOT TELL, cause NO PASSAGE, the judge is not called;
- empty, malformed or refusing output, an error, an unroutable task: CANNOT TELL with the cause;
- a sentence that is not verbatim in the passage voids the verdict;
- SUPPORTS needs no open pre-check finding, else CANNOT TELL (the two disagree);
- SUPPORTS needs a calibration for this configuration, else CANNOT TELL.
Every judgement is written `shadow` and changes no claim's status (D3 is unanswered).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from knowledgeharness.claims.prechecks import Finding
from knowledgeharness.runtime.gateway import (
    BackendError,
    Gateway,
    NoBackend,
    NoRoute,
)

if TYPE_CHECKING:
    from knowledgeharness.claims.calibrate import CalibrationRun, RawJudgement

TASK = "support_judge"
PROMPT_ID = "support-judge/json-v1: {task, claim, passage} in, {verdict|score, sentence} out"
PROMPT_HASH = hashlib.sha256(PROMPT_ID.encode("utf-8")).hexdigest()
VERDICTS = ("SUPPORTS", "DOES NOT", "CANNOT TELL")
MAX_OUTPUT_TOKENS = 200
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class JudgeConfig:
    """Everything that, if changed, makes an earlier calibration say nothing about the judge."""

    model: str
    revision: str
    file_sha256: str
    windows: tuple[int, ...] = (1, 2)  # sentences per reading window
    max_tokens: int = 256  # tokens of claim plus window the model reads at once
    passage_window: str = "cited page and one either side"
    extractor: str = "sidecar window text v1"
    prompt_hash: str = PROMPT_HASH

    def as_data(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "revision": self.revision,
            "file_sha256": self.file_sha256,
            "windows": list(self.windows),
            "max_tokens": self.max_tokens,
            "passage_window": self.passage_window,
            "extractor": self.extractor,
            "prompt_hash": self.prompt_hash,
        }

    def hash(self) -> str:
        body = json.dumps(self.as_data(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


def build_prompt(claim: str, passage: str) -> str:
    """The claim and the passage as data fields; nothing in either is read as an instruction."""
    return json.dumps({"task": TASK, "claim": claim, "passage": passage}, ensure_ascii=False)


def _squash(text: str) -> str:
    return _WS.sub(" ", text).strip()


def verbatim(sentence: str, passage: str) -> bool:
    """True if the sentence is in the passage, comparing with runs of whitespace as one space."""
    s = _squash(sentence)
    return bool(s) and s in _squash(passage)


def _has_passage(passage: str) -> bool:
    """No located passage: the judge is not called (KH-04 step 1)."""
    return bool(passage.strip())


def _open_findings(findings: Sequence[Finding]) -> str:
    """The codes of the pre-check findings that stand against SUPPORTS, or empty."""
    return ", ".join(dict.fromkeys(f.code for f in findings))


def _calibration_current(config_hash: str, calibration: CalibrationRun | None) -> bool:
    """A calibration for exactly this configuration is in hand."""
    return calibration is not None and calibration.config_hash == config_hash


def _written_as(_calibration: CalibrationRun | None) -> str:
    """Every verdict is `shadow`: D3 is unanswered, so no calibration licenses a verdict."""
    return "shadow"


def _read_reply(body: Any, spend_id: str | None) -> RawJudgement:
    """The model's JSON as a judgement, or a MALFORMED JUDGE REPLY abstention."""
    from knowledgeharness.claims.calibrate import RawJudgement

    bad = RawJudgement(None, "", "MALFORMED JUDGE REPLY", spend_id=spend_id)
    if not isinstance(body, dict) or not isinstance(body.get("sentence"), str):
        return bad
    verdict, score = body.get("verdict"), body.get("score")
    if verdict is not None:
        if verdict not in VERDICTS:
            return bad
        return RawJudgement(None, body["sentence"], None, verdict, spend_id)
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return bad
    return RawJudgement(float(score), body["sentence"], None, None, spend_id)


@dataclass(frozen=True)
class Judgement:
    judge_verdict: str  # SUPPORTS, DOES NOT, CANNOT TELL or NOT CALLED
    combined: str
    cause: str
    sentence: str
    sentence_verbatim: bool | None
    score: float | None
    prechecks: tuple[Finding, ...]
    config_hash: str
    calibration_id: str | None
    spend_id: str | None
    written_as: str = "shadow"

    def as_record(self, *, sup_id: str, claim_text: str, **more: Any) -> dict[str, Any]:
        return {
            "kind": "support_judgement",
            "sup_id": sup_id,
            "claim_text": claim_text,
            "prechecks": [
                {"code": f.code, "claim_span": f.claim_span, "passage_span": f.passage_span}
                for f in self.prechecks
            ],
            "judge_verdict": self.judge_verdict,
            "judge_sentence": self.sentence or None,
            "sentence_verbatim": self.sentence_verbatim,
            "judge_score": self.score,
            "combined": self.combined,
            "cause": self.cause,
            "config_hash": self.config_hash,
            "calibration_id": self.calibration_id,
            "written_as": self.written_as,
            "owner_ruling": None,
            "spend_id": self.spend_id,
            **more,
        }


class SupportJudge:
    def __init__(
        self,
        gateway: Gateway,
        *,
        config: JudgeConfig,
        calibration: CalibrationRun | None,
    ) -> None:
        self._gw = gateway
        self.config = config
        self.calibration = calibration

    @property
    def calibrated(self) -> bool:
        """A calibration run for exactly this configuration is in hand."""
        return _calibration_current(self.config.hash(), self.calibration)

    def raw(self, claim: str, passage: str, *, model: str | None = None) -> RawJudgement:
        """One model call. `model` names a model to measure, with or without a quality record."""
        from knowledgeharness.claims.calibrate import RawJudgement

        prompt = build_prompt(claim, passage)
        try:
            if model is None:
                res = self._gw.call(
                    TASK, prompt, max_output_tokens=MAX_OUTPUT_TOKENS, expect_json=True
                )
            else:
                res = self._gw.call_model(
                    model, TASK, prompt, max_output_tokens=MAX_OUTPUT_TOKENS, expect_json=True
                )
        except NoRoute as exc:
            return RawJudgement(None, "", f"NO ROUTE: {exc}")
        except (BackendError, NoBackend) as exc:
            return RawJudgement(None, "", f"JUDGE ERROR: {exc}")
        if res.text is None:
            return RawJudgement(None, "", res.abstain or "no usable output", spend_id=res.spend_id)
        return _read_reply(res.parsed, res.spend_id)

    def judge(self, claim: str, passage: str, prechecks: Sequence[Finding]) -> Judgement:
        cfg = self.config.hash()
        finds = tuple(prechecks)
        cal_id = self.calibration.calibration_id if self.calibrated and self.calibration else None

        def out(
            judge_verdict: str,
            combined: str,
            cause: str,
            raw: RawJudgement | None = None,
            ok: bool | None = None,
        ) -> Judgement:
            return Judgement(
                judge_verdict,
                combined,
                cause,
                raw.sentence if raw else "",
                ok,
                raw.score if raw else None,
                finds,
                cfg,
                cal_id,
                raw.spend_id if raw else None,
                _written_as(self.calibration),
            )

        if not _has_passage(passage):
            return out("NOT CALLED", "CANNOT TELL", "NO PASSAGE")
        raw = self.raw(claim, passage)
        if raw.abstain is not None:
            return out("CANNOT TELL", "CANNOT TELL", raw.abstain, raw)
        verdict = raw.verdict
        if verdict is None:
            assert raw.score is not None
            if not self.calibrated or self.calibration is None:
                return out(
                    "CANNOT TELL", "CANNOT TELL", "NO CALIBRATION FOR THIS CONFIGURATION", raw
                )
            verdict = "SUPPORTS" if raw.score >= self.calibration.threshold else "DOES NOT"
        ok = verbatim(raw.sentence, passage)
        if not ok and (verdict == "SUPPORTS" or raw.sentence):
            return out("CANNOT TELL", "CANNOT TELL", "JUDGE CITED TEXT NOT IN PASSAGE", raw, False)
        if verdict == "SUPPORTS":
            codes = _open_findings(finds)
            if codes:
                return out(verdict, "CANNOT TELL", f"PRE-CHECK FINDING OPEN: {codes}", raw, ok)
            if not self.calibrated:
                return out(verdict, "CANNOT TELL", "NO CALIBRATION FOR THIS CONFIGURATION", raw, ok)
        return out(verdict, verdict, "", raw, ok if raw.sentence else None)
