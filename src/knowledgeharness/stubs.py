"""Recording stubs: stand-ins for connectors and tools. Every call is recorded."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any


class StubError(AssertionError):
    """A recorded call that must not have happened."""


@dataclass(frozen=True)
class Call:
    op: str
    args: tuple[Any, ...]
    kwargs: dict[str, Any] = field(default_factory=dict)


class RecordingStub:
    """Any attribute is an operation. Calls are recorded in order, then answered from
    `responses` (a value, or a callable given the call's arguments) or raised from `errors`."""

    def __init__(
        self,
        name: str,
        responses: Mapping[str, Any] | None = None,
        errors: Mapping[str, BaseException] | None = None,
    ) -> None:
        self.name = name
        self.calls: list[Call] = []
        self._responses = dict(responses or {})
        self._errors = dict(errors or {})

    def __getattr__(self, op: str) -> Callable[..., Any]:
        if op.startswith("_"):
            raise AttributeError(op)

        def call(*args: Any, **kwargs: Any) -> Any:
            self.calls.append(Call(op, args, dict(kwargs)))
            if op in self._errors:
                raise self._errors[op]
            response = self._responses.get(op)
            return response(*args, **kwargs) if callable(response) else response

        return call

    def count(self, op: str) -> int:
        return sum(1 for c in self.calls if c.op == op)

    def assert_no_calls(self, *ops: str) -> None:
        seen = [c for c in self.calls if c.op in ops]
        if seen:
            raise StubError(f"{self.name}: forbidden calls made: {[c.op for c in seen]}")
