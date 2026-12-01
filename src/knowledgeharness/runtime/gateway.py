"""Model Gateway and Spend Ledger (KH-36, KH-43, D33): the only way any component calls a model.

Routes are the owner's local models and the logged-in CLI. No API route to a hosted model exists
(D7): this module opens no connection itself; a backend is an object handed in. `stub` is a test
route and is on only when the profile says so.

Routing order (D33), for each task type: the smallest local model whose quality record is
adequate; then the next larger local model; the logged-in CLI only when no local model qualifies
and the profile lets text leave the machine (D7). A task type with no quality record is not run
locally. Each step up is recorded, with its reason, in the ledger row of the call it led to; a
task that cannot be routed is refused and the refusal is recorded.

Spend is capped in tokens (local models have no price and the CLI's is unknown), named before the
run starts. Before a call the gateway estimates what it will use (prompt characters / 4, rounded
up, plus the call's output limit); if that exceeds what is left it stops the run, records STOPPED
with the reason and makes no call. Every call, probes included, gets one ledger row before the
answer is returned. Output that is empty, malformed where JSON was expected, or a refusal is
returned as an abstention with no text, never as an answer, and is not retried elsewhere.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from knowledgeharness.clock import Clock
from knowledgeharness.records import RecordStoreError
from knowledgeharness.runtime.profile import InstallationProfile, ModelSpec
from knowledgeharness.runtime.quality import QualityRecords
from knowledgeharness.runtime.runs import RunLog
from knowledgeharness.runtime.stores import append_record, stamp

ROUTES = ("local", "cli", "stub")


class NoRoute(RuntimeError):
    """No route may run this task type."""


class NoBackend(RuntimeError):
    """The route names a model nothing was handed in for."""


class CapReached(RuntimeError):
    """The run's spend cap would be passed; the run is stopped."""


class BackendError(RuntimeError):
    """The model's backend failed."""


class LedgerFailed(RuntimeError):
    """A call could not be ledgered, so its answer is withheld."""


@dataclass(frozen=True)
class Completion:
    text: str
    tokens_in: int
    tokens_out: int
    cost: float | None = None  # None: not known (written "unknown" for the CLI)
    version: str = ""
    finish_reason: str = "stop"  # "stop", "length" or "refusal"


class Backend(Protocol):
    def complete(self, prompt: str, *, max_output_tokens: int) -> Completion: ...


@dataclass(frozen=True)
class Escalation:
    frm: str
    to: str
    reason: str

    def as_data(self) -> dict[str, str]:
        return {"from": self.frm, "to": self.to, "reason": self.reason}


@dataclass(frozen=True)
class Route:
    route: str  # local | cli | stub | refused
    model: str | None
    escalations: tuple[Escalation, ...] = ()


@dataclass(frozen=True)
class GatewayResult:
    text: str | None  # None when the output was unusable
    parsed: Any
    route: str
    model: str
    abstain: str | None  # why there is no text
    spend_id: str
    truncated: bool
    escalations: tuple[Escalation, ...]


def _record_adequate(record: Mapping[str, Any] | None) -> bool:
    """A model may run a task type only if its latest record for it clears the task's bar."""
    if record is None or int(record["of"]) <= 0:
        return False
    return int(record["caught"]) / int(record["of"]) >= float(record["threshold"])


def _why_not(task_type: str, model: str, record: Mapping[str, Any] | None) -> str:
    if record is None:
        return f"no quality record for task {task_type!r} on model {model!r}"
    if int(record["of"]) <= 0:
        return f"the quality record for {task_type!r} on {model!r} has no cases"
    return (
        f"quality record {record['caught']}/{record['of']} for {task_type!r} on {model!r} "
        f"is below the threshold {record['threshold']}"
    )


def _unusable_reason(text: str, finish_reason: str, expect_json: bool) -> str | None:
    """Why an answer must not be used, or None if it may be."""
    if finish_reason == "refusal":
        return "refused: the model declined"
    if not text.strip():
        return "empty output"
    if expect_json:
        try:
            json.loads(text)
        except ValueError:
            return "malformed JSON"
    return None


def _over_cap(estimate: int, remaining: int) -> bool:
    return estimate > remaining


def _write_ledger_row(profile: InstallationProfile, row: dict[str, Any], clock: Clock) -> None:
    append_record(profile.path("spend.jsonl"), row, clock=clock)


def _estimate_tokens(prompt: str, max_output_tokens: int) -> int:
    return math.ceil(len(prompt) / 4) + max_output_tokens


class Router:
    """The per-task routing table, computed from the profile and the quality records."""

    def __init__(self, profile: InstallationProfile, quality: QualityRecords) -> None:
        self._profile = profile
        self._quality = quality

    def route(self, task_type: str) -> Route:
        gw = self._profile.gateway
        if gw.stub:
            return Route("stub", "stub")
        locals_ = sorted(
            (m for m in gw.models if m.route == "local"), key=lambda m: (m.size, m.name)
        )
        cli = next((m for m in gw.models if m.route == "cli"), None)
        cli_ok = cli is not None and gw.cli_text_may_leave
        skipped: list[tuple[str, str]] = []  # (model, why it did not qualify)
        for model in locals_:
            record = self._quality.latest(task_type, model.name)
            if _record_adequate(record):
                return Route("local", model.name, self._steps(skipped, model.name))
            skipped.append((model.name, _why_not(task_type, model.name, record)))
        if cli_ok and cli is not None:
            if not skipped:
                skipped.append(("local", "no local model is configured"))
            return Route("cli", cli.name, self._steps(skipped, cli.name, d7=True))
        tail = (
            "no logged-in CLI is configured"
            if cli is None
            else "the logged-in CLI is not permitted: text stays on this machine (D7)"
        )
        why = "; ".join(w for _m, w in skipped) or "no local model is configured"
        raise NoRoute(f"no route for task {task_type!r}: {why}; {tail}")

    @staticmethod
    def _steps(
        skipped: list[tuple[str, str]], target: str, *, d7: bool = False
    ) -> tuple[Escalation, ...]:
        out: list[Escalation] = []
        for i, (model, why) in enumerate(skipped):
            to = skipped[i + 1][0] if i + 1 < len(skipped) else target
            if to == target and d7:
                why = (
                    f"{why}; no local model qualifies and the profile lets text reach the CLI (D7)"
                )
            out.append(Escalation(model, to, why))
        return tuple(out)

    def table(self, task_types: Sequence[str]) -> dict[str, Route]:
        out: dict[str, Route] = {}
        for task in task_types:
            try:
                out[task] = self.route(task)
            except NoRoute:
                out[task] = Route("refused", None)
        return out


class Gateway:
    def __init__(
        self,
        profile: InstallationProfile,
        *,
        quality: QualityRecords,
        backends: Mapping[str, Backend],
        clock: Clock,
        run_id: str,
        cap_tokens: int,
    ) -> None:
        if cap_tokens < 0:
            raise ValueError("the spend cap cannot be negative")
        self._profile = profile
        self._router = Router(profile, quality)
        self._backends = dict(backends)
        self._clock = clock
        self._run_id = run_id
        self._cap = cap_tokens
        self._runs = RunLog(profile, clock)
        self._stop_message: str | None = None
        self.calls_made = 0
        self.tokens_used = 0
        self.cost_total = 0.0

    @property
    def remaining(self) -> int:
        return self._cap - self.tokens_used

    # -- routing ------------------------------------------------------------------------

    def route(self, task_type: str) -> Route:
        return self._router.route(task_type)

    def table(self, task_types: Sequence[str]) -> dict[str, Route]:
        return self._router.table(task_types)

    # -- calls --------------------------------------------------------------------------

    def call(
        self,
        task_type: str,
        prompt: str,
        *,
        max_output_tokens: int,
        probe: bool = False,
        expect_json: bool = False,
    ) -> GatewayResult:
        self._raise_if_stopped()
        try:
            route = self.route(task_type)
        except NoRoute as exc:
            self._ledger(
                {
                    "kind": "route_refused",
                    "run_id": self._run_id,
                    "task_type": task_type,
                    "reason": str(exc),
                }
            )
            raise
        return self._invoke(route, task_type, prompt, max_output_tokens, probe, expect_json)

    def probe(self, model: str) -> GatewayResult:
        """A minimal call to one named model: ledgered and capped like any other."""
        spec: ModelSpec | None = next(
            (m for m in self._profile.gateway.models if m.name == model), None
        )
        if spec is None:
            raise NoBackend(f"no model named {model!r} in the profile")
        self._raise_if_stopped()
        return self._invoke(Route(spec.route, spec.name), "probe", "ping", 10, True, False)

    def call_model(
        self,
        model: str,
        task_type: str,
        prompt: str,
        *,
        max_output_tokens: int,
        expect_json: bool = False,
    ) -> GatewayResult:
        """A measurement call: one named model, whether or not it has a quality record for the
        task. It exists so a record can be made (KH-43, increment 11 and the calibration run);
        it is ledgered and capped like any call and its row says `measurement`. No component
        may use it to run a task for its result."""
        spec: ModelSpec | None = next(
            (m for m in self._profile.gateway.models if m.name == model), None
        )
        if spec is None:
            raise NoBackend(f"no model named {model!r} in the profile")
        self._raise_if_stopped()
        return self._invoke(
            Route(spec.route, spec.name),
            task_type,
            prompt,
            max_output_tokens,
            False,
            expect_json,
            measurement=True,
        )

    def _raise_if_stopped(self) -> None:
        if self._stop_message is not None:
            raise CapReached(self._stop_message)

    def _invoke(
        self,
        route: Route,
        task_type: str,
        prompt: str,
        max_output_tokens: int,
        probe: bool,
        expect_json: bool,
        *,
        measurement: bool = False,
    ) -> GatewayResult:
        assert route.model is not None
        backend = self._backends.get(route.model)
        if backend is None:
            raise NoBackend(f"no backend was handed in for model {route.model!r}")
        estimate = _estimate_tokens(prompt, max_output_tokens)
        if _over_cap(estimate, self.remaining):
            self._stop(estimate)
        cap_before = self.remaining
        outcome, reason, text, parsed, truncated = "ok", None, None, None, False
        tokens_in = tokens_out = 0
        cost: float | str = 0.0
        version = ""
        error: Exception | None = None
        try:
            done = backend.complete(prompt, max_output_tokens=max_output_tokens)
        except Exception as exc:
            error = exc
            outcome, reason = "error", f"{type(exc).__name__}: {exc}"
        else:
            tokens_in, tokens_out, version = done.tokens_in, done.tokens_out, done.version
            truncated = done.finish_reason == "length" or done.tokens_out > max_output_tokens
            cost = self._cost(route.route, done.cost)
            bad = _unusable_reason(done.text, done.finish_reason, expect_json)
            if bad is not None:
                outcome, reason = "abstained", bad
            else:
                text = done.text
                parsed = json.loads(text) if expect_json else None
        self.calls_made += 1
        self.tokens_used += tokens_in + tokens_out
        if isinstance(cost, float):
            self.cost_total += cost
        spend_id = f"{self._run_id}/call-{self.calls_made:04d}"
        self._ledger(
            {
                "kind": "spend",
                "spend_id": spend_id,
                "run_id": self._run_id,
                "task_type": task_type,
                "route": route.route,
                "model": route.model,
                "version": version,
                "tokens_in": tokens_in,
                "tokens_out": tokens_out,
                "cost": cost,
                "cap_before": cap_before,
                "cap_after": self.remaining,
                "probe": probe,
                "measurement": measurement,
                "truncated": truncated,
                "outcome": outcome,
                "reason": reason,
                "escalations": [e.as_data() for e in route.escalations],
            }
        )
        if error is not None:
            raise BackendError(f"{route.model}: {error}") from error
        return GatewayResult(
            text, parsed, route.route, route.model, reason, spend_id, truncated, route.escalations
        )

    @staticmethod
    def _cost(route: str, cost: float | None) -> float | str:
        if cost is not None:
            return float(cost)
        return "unknown" if route == "cli" else 0.0

    def _stop(self, estimate: int) -> None:
        self._stop_message = (
            f"run stopped at the spend cap: {max(self.remaining, 0)} of {self._cap} tokens left, "
            f"the next call needs about {estimate}"
        )
        self._runs.finish(self._run_id, "STOPPED", reason=self._stop_message)
        raise CapReached(self._stop_message)

    def _ledger(self, row: dict[str, Any]) -> None:
        try:
            _write_ledger_row(self._profile, stamp("GW", row), self._clock)
        except (OSError, RecordStoreError) as exc:
            self._stop_message = f"the spend ledger cannot be written: {exc}"
            raise LedgerFailed(self._stop_message) from exc
