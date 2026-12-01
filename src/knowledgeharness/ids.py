"""Record ids: `<prefix>-<26-char sortable id>` (data model section 1).

The 26 characters are 128 bits in Crockford base32: 48 bits of milliseconds since
the Unix epoch, then 80 random bits. Ids from one clock sort by time.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import UTC, datetime

from knowledgeharness.clock import Clock

PREFIXES = (
    "run", "item", "rcpt", "prop", "claim", "cchk", "sup", "rw",
    "aiu", "gate", "rul", "own", "wa", "step", "brf", "atm", "wop",
)  # fmt: skip

_ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def _encode(value: int, length: int) -> str:
    out = []
    for _ in range(length):
        out.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(out))


def new_id(prefix: str, clock: Clock, randbytes: Callable[[int], bytes] = os.urandom) -> str:
    if prefix not in PREFIXES:
        raise ValueError(f"unknown id prefix: {prefix!r}")
    millis = int(clock.now().timestamp() * 1000)
    if not 0 <= millis < 2**48:
        raise ValueError("time out of range for an id")
    rand = int.from_bytes(randbytes(10), "big")
    return f"{prefix}-{_encode((millis << 80) | rand, 26)}"


def id_time(record_id: str) -> datetime:
    """The time encoded in an id, to the millisecond."""
    body = record_id.rsplit("-", 1)[1]
    value = 0
    for ch in body[:10]:
        value = value * 32 + _ALPHABET.index(ch)
    return datetime.fromtimestamp(value / 1000, tz=UTC)
