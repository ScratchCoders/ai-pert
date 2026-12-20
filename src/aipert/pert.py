"""Classic PERT and critical-path baseline (SRS 6.3, FR-04, FR-08)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist


@dataclass(frozen=True)
class ClassicEstimate:
    o: float
    m: float
    p: float

    def __post_init__(self) -> None:
        if not 0 <= self.o <= self.m <= self.p:
            raise ValueError(f"need 0 <= O <= M <= P, got {self.o}, {self.m}, {self.p}")

    @property
    def expected(self) -> float:
        return (self.o + 4 * self.m + self.p) / 6

    @property
    def sd(self) -> float:
        return (self.p - self.o) / 6


@dataclass(frozen=True)
class ClassicForecast:
    """Deterministic critical path with PERT's normal approximation."""

    mean: float
    sd: float
    critical_path: tuple[str, ...]

    def quantile(self, q: float) -> float:
        if self.sd == 0:
            return self.mean
        return max(0.0, self.mean + self.sd * NormalDist().inv_cdf(q))


def critical_path(
    order: list[str],
    preds: dict[str, list[str]],
    durations: dict[str, float],
    variances: dict[str, float],
) -> ClassicForecast:
    """Forward pass over ``order`` (a topological order) using expected durations."""
    finish: dict[str, float] = {}
    driver: dict[str, str | None] = {}
    for tid in order:
        drv = None
        for pre in preds[tid]:
            if drv is None or finish[pre] > finish[drv]:
                drv = pre
        start = finish[drv] if drv is not None else 0.0
        finish[tid] = start + durations[tid]
        driver[tid] = drv
    if not order:
        return ClassicForecast(0.0, 0.0, ())
    end = max(order, key=lambda t: finish[t])
    path = []
    node: str | None = end
    while node is not None:
        path.append(node)
        node = driver[node]
    path.reverse()
    var = sum(variances[t] for t in path)
    return ClassicForecast(finish[end], math.sqrt(var), tuple(path))
