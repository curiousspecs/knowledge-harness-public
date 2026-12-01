"""Detector results as caught/of with an exact binomial 95% interval (test plan section 5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import comb

_ALPHA = 0.05


def _upper_tail(k: int, n: int, p: float) -> float:
    """P(X >= k) for X ~ Binomial(n, p)."""
    return sum(comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(k, n + 1))


def _lower(k: int, n: int) -> float:
    if k == 0:
        return 0.0
    lo, hi = 0.0, 1.0
    for _ in range(100):  # P(X >= k) rises with p
        mid = (lo + hi) / 2
        if _upper_tail(k, n, mid) < _ALPHA / 2:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _upper(k: int, n: int) -> float:
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(100):  # P(X <= k) = 1 - P(X >= k+1) falls with p
        mid = (lo + hi) / 2
        if 1 - _upper_tail(k + 1, n, mid) > _ALPHA / 2:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


@dataclass(frozen=True)
class Rate:
    caught: int
    of: int
    low: float = field(init=False)
    high: float = field(init=False)

    def __post_init__(self) -> None:
        if self.of < 0 or not 0 <= self.caught <= self.of:
            raise ValueError(f"bad rate {self.caught}/{self.of}")
        low, high = (
            (0.0, 1.0)
            if self.of == 0
            else (_lower(self.caught, self.of), _upper(self.caught, self.of))
        )
        object.__setattr__(self, "low", low)
        object.__setattr__(self, "high", high)

    def __str__(self) -> str:
        if self.of == 0:
            return "not checked"
        return f"{self.caught}/{self.of} (95% CI {self.low:.2f} to {self.high:.2f})"
