"""Monte Carlo forecast over the dependency graph (SRS 6.4, FR-07, FR-08, FR-09, FR-13).

All runs are simulated at once with numpy arrays, so 50 tasks x 10,000 runs takes
well under a second (NFR-01).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np

from .pert import ClassicForecast, critical_path
from .priors import default_priors
from .project import Project

PERCENTILES = (50, 80, 95)


@dataclass(frozen=True)
class TaskResult:
    id: str
    name: str
    expected: float
    sd: float
    classic_expected: float
    classic_sd: float
    criticality: float
    variance_share: float
    high_risk: bool
    done: bool
    defaults_used: frozenset[str]


@dataclass
class ForecastResult:
    project: Project
    runs: int
    seed: int | None
    finish_days: np.ndarray = field(repr=False)
    tasks: list[TaskResult]
    classic: ClassicForecast
    assumptions: dict

    # ---- percentiles ------------------------------------------------------
    def days(self, q: float) -> float:
        return float(np.percentile(self.finish_days, q))

    def date(self, q: float) -> dt.date:
        return self.project.to_date(self.days(q))

    @property
    def p50(self) -> dt.date:
        return self.date(50)

    @property
    def p80(self) -> dt.date:
        return self.date(80)

    @property
    def p95(self) -> dt.date:
        return self.date(95)

    @property
    def mean_days(self) -> float:
        return float(self.finish_days.mean())

    def classic_date(self, q: float) -> dt.date:
        return self.project.to_date(self.classic.quantile(q / 100))

    def probability_by(self, working_days: float) -> float:
        """Share of simulated outcomes finishing within ``working_days``."""
        return float((self.finish_days <= working_days).mean())

    def risk_ranking(self) -> list[TaskResult]:
        """Tasks by their share of schedule variance, largest first (FR-09)."""
        return sorted(self.tasks, key=lambda t: (-t.variance_share, t.id))

    def summary(self) -> dict:
        return {
            "runs": self.runs,
            "seed": self.seed,
            **{f"p{q}_days": round(self.days(q), 2) for q in PERCENTILES},
            **{f"p{q}_date": self.date(q).isoformat() for q in PERCENTILES},
            "classic_pert_days": round(self.classic.mean, 2),
            "classic_pert_p80_date": self.classic_date(80).isoformat(),
        }


def forecast(project: Project, runs: int | None = None, seed: int | None = None) -> ForecastResult:
    """Simulate the project ``runs`` times and summarise the finish dates.

    Finished tasks (status ``done`` with an ``actual`` time) are fixed at that time
    (FR-13). A fixed ``seed`` gives identical results on repeat runs (NFR-05).
    """
    runs = runs or project.runs
    if runs < 1:
        raise ValueError("runs must be at least 1")
    rng = np.random.default_rng(seed)
    tasks = project.by_id
    order = project.order
    n = len(order)

    durations = np.empty((n, runs))
    for i, tid in enumerate(order):
        t = tasks[tid]
        if t.is_done:
            durations[i] = t.actual
            continue
        success = rng.random(runs) < t.p_success
        agent = t.agent_path.sample(rng, runs)
        fallback = t.fallback_path.sample(rng, runs)
        durations[i] = np.where(success, agent, fallback)

    index = {tid: i for i, tid in enumerate(order)}
    finish = np.empty((n, runs))
    driver = np.full((n, runs), -1, dtype=np.int64)  # predecessor that set the start
    for i, tid in enumerate(order):
        preds = [index[d] for d in tasks[tid].depends_on]
        if preds:
            pf = finish[preds]
            arg = pf.argmax(axis=0)
            start = pf[arg, np.arange(runs)]
            driver[i] = np.asarray(preds)[arg]
        else:
            start = np.zeros(runs)
        finish[i] = start + durations[i]

    if n:
        end_idx = finish.argmax(axis=0)
        finish_days = finish[end_idx, np.arange(runs)]
        on_path = np.zeros((n, runs), dtype=bool)
        on_path[end_idx, np.arange(runs)] = True
        for i in range(n - 1, -1, -1):  # reverse topological order
            d = driver[i]
            mask = on_path[i] & (d >= 0)
            on_path[d[mask], np.nonzero(mask)[0]] = True
        criticality = on_path.mean(axis=1)
    else:
        finish_days = np.zeros(runs)
        criticality = np.zeros(0)

    results = []
    weights = []
    for i, tid in enumerate(order):
        t = tasks[tid]
        var = 0.0 if t.is_done else t.variance()
        weights.append(criticality[i] * var)
    total = sum(weights) or 1.0
    for i, tid in enumerate(order):
        t = tasks[tid]
        c = t.classic()
        results.append(
            TaskResult(
                id=tid,
                name=t.name,
                expected=t.actual if t.is_done else t.expected(),
                sd=0.0 if t.is_done else t.sd(),
                classic_expected=t.actual if t.is_done else c.expected,
                classic_sd=0.0 if t.is_done else c.sd,
                criticality=float(criticality[i]),
                variance_share=weights[i] / total,
                high_risk=(not t.is_done) and t.is_high_risk(),
                done=t.is_done,
                defaults_used=t.defaults_used,
            )
        )

    classic = critical_path(
        order,
        {tid: tasks[tid].depends_on for tid in order},
        {r.id: r.classic_expected for r in results},
        {r.id: r.classic_sd**2 for r in results},
    )
    priors = (tasks[order[0]].priors if n else None) or default_priors()
    assumptions = {
        "runs": runs,
        "seed": seed,
        "start": project.start.isoformat(),
        "working_week": project.working_week,
        "units": "working days",
        "path_model": "lognormal; O/M/P read as 5th percentile / median / 95th percentile",
        "fallback": "one fallback path covers both rescued and abandoned outcomes",
        "reviewer_queues": "not modelled in v0.1",
        "priors_source": priors.source,
        "priors_date": priors.date,
        "priors_placeholder": priors.placeholder,
    }
    return ForecastResult(
        project=project,
        runs=runs,
        seed=seed,
        finish_days=finish_days,
        tasks=results,
        classic=classic,
        assumptions=assumptions,
    )
