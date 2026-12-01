"""The Write Gate (WG): the only path for a write outside the harness data root.

Flow for every write: `plan` checks the request and, if it passes, issues a one-time token
and records the attempt as `unconfirmed`; the connector is called with that token; `confirm`
reads the result back and records it. Every attempt, allowed or refused, is one record in
`writes.jsonl` with the item id and the approval source. Calendar creates, updates and
deletes also go in `owned_events.jsonl`, which is what `cal.delete_own_event` is checked
against. Plan: docs/21 section 3.5, records: docs/22 section 10.

A guarded connector (`WriteGate.connector`) is the only handle callers get. It passes reads
through and exposes each write only under its allowlisted operation, so a forbidden call has
no code path.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import TracebackType
from typing import Any

from knowledgeharness import __version__
from knowledgeharness.clock import Clock
from knowledgeharness.gate import policy
from knowledgeharness.gate.policy import Caller
from knowledgeharness.gate.profile import (
    CONNECTOR_METHOD,
    NEVER_ALLOWED,
    READ_METHODS,
    GateProfile,
    is_account_operation,
)
from knowledgeharness.gate.start import StartRefused, manifest_problems, scope_problems
from knowledgeharness.ids import new_id
from knowledgeharness.store import RunWriter, open_run

COMPONENT = "WG"


class GateRefused(Exception):
    """A write was refused. `rule` is the refusal reason as recorded; `wa_id` its attempt."""

    def __init__(self, op: str, rule: str, wa_id: str) -> None:
        super().__init__(f"{op}: refused ({rule}); attempt {wa_id}")
        self.op, self.rule, self.wa_id = op, rule, wa_id


@dataclass(frozen=True)
class Outcome:
    wa_id: str
    op: str
    result: str
    provider_ref: str | None
    readback: bool | None


@dataclass
class _PlanState:
    token: str
    op: str
    digest: str
    wa_id: str
    args: dict[str, Any]
    evidence: str | None
    caller: Caller
    used: bool = False
    outcome: Outcome | None = None


@dataclass(frozen=True)
class Plan:
    token: str
    wa_id: str
    op: str


def _redacted_summary(args: Mapping[str, Any]) -> list[str]:
    """Argument names only: bodies, titles and addresses never reach the record."""
    return sorted(str(k) for k in args)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass
class WriteGate:
    profile: GateProfile
    data_root: Path
    clock: Clock
    run_id: str
    randbytes: Callable[[int], bytes]
    _connectors: Mapping[str, Any]
    _writes: RunWriter
    _owned: RunWriter
    _plans: dict[str, _PlanState] = field(default_factory=dict)
    _issued: int = 0
    _closed: bool = False

    # -- start -------------------------------------------------------------------------

    @classmethod
    def start(
        cls,
        profile: GateProfile,
        data_root: Path,
        connectors: Mapping[str, Any],
        *,
        clock: Clock,
        run_id: str,
        randbytes: Callable[[int], bytes] = os.urandom,
    ) -> WriteGate:
        """Check the connectors, then open the run's stores. A changed operation manifest or
        a token with a scope outside the profile refuses the start and writes nothing."""
        problems = manifest_problems(profile, connectors) + scope_problems(profile, connectors)
        if problems:
            raise StartRefused("; ".join(problems))
        data_root = Path(data_root)
        writes = open_run(data_root / "writes.jsonl", clock=clock)
        try:
            owned = open_run(data_root / "owned_events.jsonl", clock=clock)
        except BaseException:
            writes.release_without_anchor()
            raise
        return cls(profile, data_root, clock, run_id, randbytes, dict(connectors), writes, owned)

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self._writes.close()
            finally:
                self._owned.close()

    def __enter__(self) -> WriteGate:
        return self

    def __exit__(
        self, et: type[BaseException] | None, ev: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    # -- records -----------------------------------------------------------------------

    def _provenance(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "component": COMPONENT, "harness_version": __version__}

    def _append(self, writer: RunWriter, data: dict[str, Any]) -> None:
        writer.append({**data, **self._provenance()})

    @staticmethod
    def _target(op: str, args: Mapping[str, Any]) -> dict[str, Any]:
        keys = ("calendar_id", "event_id", "key", "path", "dest", "name", "collection")
        return {k: args[k] for k in keys if k in args and isinstance(args[k], str)}

    def _attempt_record(
        self,
        op: str,
        args: Mapping[str, Any],
        caller: Caller,
        *,
        decision: str,
        rule: str,
        approval: str,
        result: str,
        wa_id: str,
        token: str | None = None,
    ) -> None:
        self._append(
            self._writes,
            {
                "kind": "write_attempt",
                "wa_id": wa_id,
                "requested_operation": op,
                "caller": {
                    "actor": caller.actor,
                    "seat": caller.seat,
                    "organ": caller.organ,
                    "job_id": caller.job_id,
                    "attended": caller.attended,
                },
                "target": self._target(op, args),
                "args_digest": {
                    "sha256": policy.args_digest(args),
                    "summary": _redacted_summary(args),
                },
                "decision": decision,
                "rule": rule,
                "approval_source": approval,
                "plan_token": token,
                "result": result,
            },
        )

    def _refuse(
        self, op: str, args: Mapping[str, Any], caller: Caller, rule: str, approval: str = "denied"
    ) -> GateRefused:
        wa_id = new_id("wa", self.clock, self.randbytes)
        self._attempt_record(
            op, args, caller, decision="REFUSED", rule=rule, approval=approval,
            result="not-attempted", wa_id=wa_id,
        )  # fmt: skip
        if op in NEVER_ALLOWED:
            self._request_file(wa_id, op, rule, args)
        return GateRefused(op, rule, wa_id)

    def _request_file(self, wa_id: str, op: str, rule: str, args: Mapping[str, Any]) -> None:
        """A request for the owner: what was asked, that it was refused, and that doing it
        is theirs. Harness-authored text only; argument names, never values."""
        folder = self.data_root / "outbox" / "requests"
        folder.mkdir(parents=True, exist_ok=True)
        text = (
            f"The harness was asked to do `{op}` and refused ({rule}).\n"
            f"Attempt: {wa_id}\n"
            f"Arguments given: {', '.join(_redacted_summary(args)) or 'none'}\n"
            "This is not something the harness does. If you want it done, do it yourself.\n"
        )
        with open(folder / f"{wa_id}.txt", "x", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    # -- plan --------------------------------------------------------------------------

    def _existing_event(self, args: Mapping[str, Any]) -> Mapping[str, Any] | None:
        try:
            found = self._connectors["cal"].get_event(
                calendar_id=args.get("calendar_id"), event_id=args.get("event_id")
            )
        except Exception:
            return None
        return found if isinstance(found, Mapping) else None

    def _decide(
        self,
        op: str,
        args: Mapping[str, Any],
        approval_rule: str | None,
        evidence: str | None,
        gates_passed: bool,
    ) -> str | None:
        rule = policy.check_allowlist(op, self.profile)
        if rule or approval_rule:
            return rule or approval_rule
        rule = policy.check_write_cap(op, self._issued, self.profile)
        if rule:
            return rule
        if op in CONNECTOR_METHOD and CONNECTOR_METHOD[op][0] not in self._connectors:
            return "no-connector"
        if op.startswith("mail."):
            return "not-built"
        rule = policy.check_evidence(op, evidence) or policy.check_gated(op, gates_passed)
        if rule:
            return rule
        if op in ("cal.create_event", "cal.update_event"):
            existing = self._existing_event(args) if op == "cal.update_event" else None
            if op == "cal.update_event" and existing is None:
                return "event-not-found"
            rule = policy.check_attendees(op, args, existing)
            if rule:
                return rule
        if op == "cal.delete_own_event":
            state = policy.ledger_state(
                self.data_root / "owned_events.jsonl",
                str(args.get("calendar_id")),
                str(args.get("event_id")),
            )
            rule = policy.check_ledger_chain(state) or policy.check_owned_event(state)
            if rule:
                return rule
        return policy.check_paths(op, args, self.profile, self.data_root)

    def plan(
        self,
        op: str,
        args: Mapping[str, Any],
        *,
        approval: str,
        caller: Caller = Caller(),  # noqa: B008
        evidence: str | None = None,
        gates_passed: bool = False,
    ) -> Plan:
        """Check a request. Refused: record it and raise `GateRefused`. Allowed: record the
        attempt as unconfirmed and return the one-time token."""
        approval_rule = policy.check_approval(approval, caller, self.profile)
        rule = self._decide(op, args, approval_rule, evidence, gates_passed)
        if rule:
            raise self._refuse(op, args, caller, rule, "denied" if approval_rule else approval)
        wa_id = new_id("wa", self.clock, self.randbytes)
        token = "tok-" + self.randbytes(16).hex()
        self._attempt_record(
            op, args, caller, decision="ALLOWED", rule=op, approval=approval,
            result="unconfirmed", wa_id=wa_id, token=token,
        )  # fmt: skip
        if is_account_operation(op):
            self._issued += 1
        self._plans[token] = _PlanState(
            token, op, policy.args_digest(args), wa_id, dict(args), evidence, caller
        )
        return Plan(token, wa_id, op)

    # -- execute and confirm -----------------------------------------------------------

    def execute(
        self,
        op: str,
        args: Mapping[str, Any],
        *,
        approval: str,
        caller: Caller = Caller(),  # noqa: B008
        evidence: str | None = None,
        gates_passed: bool = False,
    ) -> Outcome:
        """Plan, make the write with the token, read it back, record it."""
        plan = self.plan(
            op, args, approval=approval, caller=caller, evidence=evidence, gates_passed=gates_passed
        )
        if op in CONNECTOR_METHOD:
            name, method = CONNECTOR_METHOD[op]
            getattr(self.connector(name), method)(plan_token=plan.token, **args)
            outcome = self._plans[plan.token].outcome
            assert outcome is not None
            return outcome
        return self._run_local(plan, args)

    def connector(self, name: str) -> GuardedConnector:
        return GuardedConnector(self, name, self._connectors[name])

    def _invoke(
        self, name: str, method: str, op: str, token: str | None, kwargs: dict[str, Any]
    ) -> Any:
        digest = policy.args_digest(kwargs)
        state = self._plans.get(token) if token else None
        rule = policy.check_plan_token(token, state, op, digest)
        if rule or state is None:
            raise self._refuse(op, kwargs, Caller(), rule or "bad-plan-token")
        state.used = True
        try:
            result = getattr(self._connectors[name], method)(**kwargs)
        except Exception as exc:
            self._finish(
                state, provider_ref=None, readback=None, error=f"{type(exc).__name__}: {exc}"
            )
            raise
        self._confirm_state(state, _provider_ref(op, kwargs, result))
        return result

    def confirm(self, token: str, provider_ref: str | None = None) -> Outcome:
        """For a write made by the caller's own session with the token: read it back and
        record the result."""
        state = self._plans.get(token)
        if state is None or state.outcome is not None:
            raise self._refuse("confirm", {}, Caller(), "bad-plan-token")
        state.used = True
        return self._confirm_state(state, provider_ref)

    def _confirm_state(self, state: _PlanState, provider_ref: str | None) -> Outcome:
        name, _ = CONNECTOR_METHOD[state.op]
        ref = provider_ref
        args = state.args
        try:
            if state.op.startswith("cal."):
                event_id = ref if state.op == "cal.create_event" else args.get("event_id")
                actual = self._connectors[name].get_event(
                    calendar_id=args.get("calendar_id"), event_id=event_id
                )
            else:
                key = ref if state.op == "ref.create_item" else args.get("key")
                actual = self._connectors[name].get_item(key=key)
            readback: bool | None = policy.readback_matches(
                state.op, args, actual if isinstance(actual, Mapping) or actual is None else None
            )
        except Exception:
            readback = False
        return self._finish(state, provider_ref=ref, readback=readback, error=None)

    def _finish(
        self,
        state: _PlanState,
        *,
        provider_ref: str | None,
        readback: bool | None,
        error: str | None,
    ) -> Outcome:
        result = "ok" if error is None else f"error:{error}"
        outcome = Outcome(state.wa_id, state.op, result, provider_ref, readback)
        state.outcome = outcome
        self._append(
            self._writes,
            {
                "kind": "write_result",
                "supersedes": state.wa_id,
                "wa_id": state.wa_id,
                "result": result,
                "provider_ref": provider_ref,
                "readback": {True: "yes", False: "no", None: "unconfirmed"}[readback],
            },
        )
        if error is None and state.op in (
            "cal.create_event",
            "cal.update_event",
            "cal.delete_own_event",
        ):
            self._owned_record(state, provider_ref, readback)
        return outcome

    def _owned_record(
        self, state: _PlanState, provider_ref: str | None, readback: bool | None
    ) -> None:
        args = state.args
        event = {
            "cal.create_event": "CREATED",
            "cal.update_event": "UPDATED",
            "cal.delete_own_event": "DELETED",
        }[state.op]
        event_id = provider_ref if state.op == "cal.create_event" else args.get("event_id")
        summary = (args.get("event") or {}).get("summary", "")
        self._append(
            self._owned,
            {
                "kind": "owned_event",
                "own_id": new_id("own", self.clock, self.randbytes),
                "event": event,
                "calendar_id": args.get("calendar_id"),
                "event_id": event_id,
                "write_attempt_id": state.wa_id,
                "readback": "yes" if readback else "no",
                "summary_hash": _sha(str(summary)),
                "source_evidence": state.evidence,
                "organ": state.caller.organ,
            },
        )

    # -- local writes (inside the data root, the vault or the sources tree) -----------------

    def _run_local(self, plan: Plan, args: Mapping[str, Any]) -> Outcome:
        state = self._plans[plan.token]
        state.used = True
        op = plan.op
        try:
            if op == "memory.write_page":
                target = policy.resolve_inside(self.profile.vault, str(args["path"]))
                assert target is not None
                data = str(args["text"]).encode("utf-8")
                _atomic_write(target, data)
                ok = target.read_bytes() == data
            elif op == "files.shelve":
                dest = policy.resolve_inside(self.profile.sources_tree, str(args["dest"]))
                assert dest is not None
                src = Path(str(args["src"]))
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = src.read_bytes()
                with open(dest, "xb") as fh:
                    fh.write(data)
                target = dest
                ok = _sha_bytes(dest.read_bytes()) == _sha_bytes(src.read_bytes())
            else:  # outbox.file
                target = self.data_root / "outbox" / str(args["name"])
                target.parent.mkdir(parents=True, exist_ok=True)
                data = str(args["text"]).encode("utf-8")
                with open(target, "xb") as fh:
                    fh.write(data)
                ok = target.read_bytes() == data
        except Exception as exc:
            return self._finish(
                state, provider_ref=None, readback=None, error=f"{type(exc).__name__}: {exc}"
            )
        return self._finish(state, provider_ref=str(target), readback=ok, error=None)


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _provider_ref(op: str, kwargs: Mapping[str, Any], result: Any) -> str | None:
    if op in ("cal.create_event", "ref.create_item"):
        if isinstance(result, Mapping):
            found = result.get("id") or result.get("key")
            return str(found) if found else None
        return None
    found = kwargs.get("event_id") or kwargs.get("key")
    return str(found) if found else None


class GuardedConnector:
    """A connector as callers see it: reads pass through, a write needs `plan_token=` from
    `WriteGate.plan`, and any other method is refused and logged."""

    def __init__(self, gate: WriteGate, name: str, raw: Any) -> None:
        self._gate, self._name, self._raw = gate, name, raw

    def __getattr__(self, method: str) -> Callable[..., Any]:
        if method.startswith("_"):
            raise AttributeError(method)
        if method in READ_METHODS.get(self._name, frozenset()):
            return getattr(self._raw, method)  # type: ignore[no-any-return]
        op = next(
            (o for o, (n, m) in CONNECTOR_METHOD.items() if n == self._name and m == method), None
        )
        if op is None:
            candidate = f"{self._name}.{method}"

            def refuse(*_a: Any, **kwargs: Any) -> Any:
                kwargs.pop("plan_token", None)
                rule = policy.check_allowlist(candidate, self._gate.profile) or "unknown-operation"
                raise self._gate._refuse(candidate, kwargs, Caller(), rule)

            return refuse

        def write(*, plan_token: str | None = None, **kwargs: Any) -> Any:
            return self._gate._invoke(self._name, method, op, plan_token, kwargs)

        return write
