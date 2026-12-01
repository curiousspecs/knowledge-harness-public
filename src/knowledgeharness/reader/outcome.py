"""How a read ends. Two detectors live here, as functions the T-KH-44 check can switch off:
`canary_problem` (the known-positive probe) and `completeness_defects`."""

from __future__ import annotations

from knowledgeharness.reader.items import (
    NOT_READ,
    PARTIAL,
    READ_EMPTY,
    READ_WITH_ITEMS,
    AdapterRead,
    Canary,
)


def canary_problem(canary: Canary | None, seen: bool | str) -> str | None:
    """A configured canary that was not seen means NOT-READ, whatever else came back."""
    if canary is not None and seen is not True:
        return f"canary {canary.item_id} not seen"
    return None


def completeness_defects(read: AdapterRead, cap_hits: int) -> list[str]:
    defects: list[str] = []
    if read.continuation:
        defects.append("continuation token left")
    if read.metadata_only:
        defects.append("metadata returned with no item list")
    if read.expected_count is not None and read.expected_count != len(read.items):
        defects.append(
            f"count mismatch: expected {read.expected_count}, received {len(read.items)}"
        )
    if cap_hits:
        defects.append(f"body at the length cap in {cap_hits} item(s)")
    return defects


def decide(
    read: AdapterRead, canary: Canary | None, seen: bool | str, cap_hits: int
) -> tuple[str, str]:
    """(outcome, cause). `seen` is the probe's result: True, False, or "none-configured"."""
    problem = canary_problem(canary, seen)
    if problem:
        return NOT_READ, problem
    defects = completeness_defects(read, cap_hits)
    if seen == "none-configured":
        defects.append("no canary configured")
    if defects:
        return PARTIAL, "; ".join(defects)
    return (READ_WITH_ITEMS if read.items else READ_EMPTY), ""
