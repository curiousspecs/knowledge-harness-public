"""The one writer a store is given: `memory.write_page` through the Write Gate."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from knowledgeharness.gate import Caller, WriteGate


def gate_writer(
    gate: WriteGate, *, approval: str, caller: Caller | None = None
) -> Callable[[str, str], Any]:
    who = caller if caller is not None else Caller()

    def write(path: str, text: str) -> Any:
        return gate.execute(
            "memory.write_page", {"path": path, "text": text}, approval=approval, caller=who
        )

    return write
