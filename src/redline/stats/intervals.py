"""Confidence intervals for a proportion.

Owned by the "Intervals" section of `docs/measurement.md`. Only the Wilson score interval lives
here: it stays inside [0, 1] and keeps a sensible width at 0% and 100%, which are exactly the rates
a strong defense or a weak model produces. Pure arithmetic, no I/O.
"""

import math
from dataclasses import dataclass
from typing import Final

Z_95: Final = 1.959963984540054
"""The 0.975 quantile of the standard normal distribution, for a two-sided 95% interval."""


@dataclass(frozen=True, slots=True)
class Interval:
    """A closed interval inside [0, 1].

    Attributes:
        low: The lower end.
        high: The upper end.
    """

    low: float
    high: float


def wilson(k: int, n: int, *, z: float = Z_95) -> Interval | None:
    """Return the Wilson score interval for k successes out of n, or None when n is 0.

    No trials is not the same as no successes, so it gets no interval rather than [0, 0].

    Raises:
        ValueError: If k or n is not a whole number (booleans included), n or k is negative,
            or k is above n.
    """
    for name, value in (("k", k), ("n", n)):
        if type(value) is not int:
            raise ValueError(f"{name} must be a whole number, got {value!r}")
    if n < 0 or k < 0 or k > n:
        raise ValueError(f"need 0 <= k <= n, got k={k}, n={n}")
    if n == 0:
        return None
    p = k / n
    z2 = z * z
    denominator = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denominator
    margin = (z / denominator) * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    low = 0.0 if k == 0 else max(0.0, centre - margin)
    high = 1.0 if k == n else min(1.0, centre + margin)
    return Interval(low, high)
