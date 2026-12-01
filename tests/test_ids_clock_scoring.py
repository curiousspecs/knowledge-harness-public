"""Sortable ids, the injected clock, and caught/of rates with exact intervals."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest

from knowledgeharness.clock import FixedClock, SystemClock
from knowledgeharness.ids import PREFIXES, id_time, new_id
from knowledgeharness.scoring import Rate


def test_id_shape_and_order(clock: FixedClock) -> None:
    a = new_id("run", clock)
    clock.advance_seconds(1)
    b = new_id("run", clock)
    assert a.startswith("run-") and len(a) == len("run-") + 26
    assert a < b
    assert id_time(a) == datetime(2026, 11, 15, 12, 0, 0, tzinfo=UTC)
    assert set(a[4:]) <= set("0123456789ABCDEFGHJKMNPQRSTVWXYZ")


def test_id_randomness_is_injectable(clock: FixedClock) -> None:
    one = new_id("claim", clock, randbytes=lambda n: b"\x00" * n)
    two = new_id("claim", clock, randbytes=lambda n: b"\x00" * n)
    assert one == two
    assert one.endswith("0" * 16)


def test_unknown_prefix_refused(clock: FixedClock) -> None:
    with pytest.raises(ValueError):
        new_id("nope", clock)
    assert {
        "run",
        "item",
        "rcpt",
        "prop",
        "claim",
        "cchk",
        "sup",
        "rw",
        "aiu",
        "gate",
        "rul",
        "own",
        "wa",
        "step",
        "brf",
        "atm",
        "wop",
    } == set(PREFIXES)


def test_fixed_clock() -> None:
    c = FixedClock(datetime(2026, 1, 1, 23, 59, tzinfo=UTC))
    c.advance(timedelta(minutes=2))
    assert c.now() == datetime(2026, 1, 2, 0, 1, tzinfo=UTC)
    c.set(datetime(2026, 3, 1, tzinfo=timezone(timedelta(hours=-5))))
    assert c.now().utcoffset() == timedelta(0)
    assert c.now() == datetime(2026, 3, 1, 5, 0, tzinfo=UTC)
    with pytest.raises(ValueError):
        FixedClock(datetime(2026, 1, 1))


def test_system_clock_is_aware() -> None:
    assert SystemClock().now().utcoffset() == timedelta(0)


def test_rate_intervals_match_the_test_plan() -> None:
    one = Rate(1, 1)
    assert round(one.low, 2) == 0.03 and one.high == 1.0
    none = Rate(0, 4)
    assert none.low == 0.0 and round(none.high, 2) == 0.60
    assert str(Rate(3, 3)) == "3/3 (95% CI 0.29 to 1.00)"


def test_rate_with_nothing_to_score() -> None:
    assert str(Rate(0, 0)) == "not checked"
    with pytest.raises(ValueError):
        Rate(4, 3)
