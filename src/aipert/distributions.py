"""Path-duration distributions (SRS 6.2).

Each path's duration is lognormal. A three-point estimate (O, M, P) is read as
O = 5th percentile, M = median, P = 95th percentile (see ADR 0002, decision 2).
"""

from __future__ import annotations

import math
import warnings
from dataclasses import dataclass
from statistics import NormalDist

import numpy as np

Z95 = NormalDist().inv_cdf(0.95)  # 1.6448...

#: Fits whose O or P are reproduced worse than this trigger a warning.
FIT_TOLERANCE = 0.10


class AsymmetricEstimateWarning(UserWarning):
    """The three points are too asymmetric for a lognormal to reproduce O and P."""


@dataclass(frozen=True)
class PathEstimate:
    """A lognormal duration in working days, given by the log-median ``mu`` and ``sigma``."""

    mu: float
    sigma: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.mu):
            raise ValueError("mu must be finite")
        if self.sigma < 0 or not math.isfinite(self.sigma):
            raise ValueError("sigma must be a finite number >= 0")

    # ---- constructors -------------------------------------------------
    @classmethod
    def from_value(cls, m: float, sigma: float) -> PathEstimate:
        """A single value ``m`` (the median) with a given spread ``sigma``."""
        if m <= 0:
            raise ValueError("a duration must be greater than 0")
        return cls(math.log(m), sigma)

    @classmethod
    def from_three_point(cls, o: float, m: float, p: float) -> PathEstimate:
        """Fit from optimistic / most likely / pessimistic (SRS 6.2)."""
        if not 0 < o <= m <= p:
            raise ValueError(f"need 0 < O <= M <= P, got O={o}, M={m}, P={p}")
        sigma = (math.log(p) - math.log(o)) / (2 * Z95)
        est = cls(math.log(m), sigma)
        err = est.fit_error(o, p)
        if err > FIT_TOLERANCE:
            warnings.warn(
                f"three-point estimate ({o}, {m}, {p}) is asymmetric: the lognormal fit "
                f"misses O or P by {err:.0%}. M is kept exactly as the median.",
                AsymmetricEstimateWarning,
                stacklevel=2,
            )
        return est

    # ---- properties ---------------------------------------------------
    @property
    def median(self) -> float:
        return math.exp(self.mu)

    @property
    def mean(self) -> float:
        return math.exp(self.mu + self.sigma**2 / 2)

    @property
    def variance(self) -> float:
        s2 = self.sigma**2
        return math.expm1(s2) * math.exp(2 * self.mu + s2)

    def quantile(self, q: float) -> float:
        if self.sigma == 0:
            return self.median
        return math.exp(self.mu + self.sigma * NormalDist().inv_cdf(q))

    def fit_error(self, o: float, p: float) -> float:
        """Largest relative error when reproducing O (5th) and P (95th percentile)."""
        return max(abs(self.quantile(0.05) - o) / o, abs(self.quantile(0.95) - p) / p)

    def sample(self, rng: np.random.Generator, n: int) -> np.ndarray:
        return rng.lognormal(self.mu, self.sigma, n)


def make_path(value, default_sigma: float | None = None) -> PathEstimate:
    """Turn user input into a :class:`PathEstimate`.

    Accepts a ``PathEstimate``, a number (median, spread from ``default_sigma``) or
    a three-point tuple ``(O, M, P)``.
    """
    if isinstance(value, PathEstimate):
        return value
    if isinstance(value, (int, float)):
        if default_sigma is None:
            raise ValueError("a single value needs a default sigma (from the priors)")
        return PathEstimate.from_value(float(value), default_sigma)
    values = tuple(value)
    if len(values) == 3:
        return PathEstimate.from_three_point(*map(float, values))
    raise ValueError(f"expected a number or (O, M, P), got {value!r}")
