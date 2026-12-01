"""Evidence kinds: what may stand behind a close, checked against a list.

The owner's existing tool takes any string. Here a close names a kind from `EVIDENCE_KINDS` and
something after it, so that "because I said so" cannot pass as `walk:`.
"""

from __future__ import annotations

# said: the owner's word; walk: a review sitting; file: a path; mail: a message; cal: an event;
# tick: a box ticked by hand; cascade: closed because the task it waited for closed.
EVIDENCE_KINDS = ("said", "walk", "file", "mail", "cal", "tick", "cascade")
_BARE = ("tick",)


def evidence_problem(value: str | None) -> str | None:
    """Why `value` is not acceptable evidence, or None."""
    if value is None or not value.strip():
        return "no evidence"
    kind, sep, rest = value.strip().partition(":")
    if kind not in EVIDENCE_KINDS:
        return f"evidence kind {kind!r} is not one of {', '.join(EVIDENCE_KINDS)}"
    if kind in _BARE:
        return None
    if not sep or not rest.strip():
        return f"evidence kind {kind} has nothing behind it"
    return None
