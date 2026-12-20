"""A task as a mixture of an agent path and a fallback path (SRS 6.1; FR-01, 03-06)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from enum import StrEnum

from .distributions import PathEstimate, make_path
from .pert import ClassicEstimate
from .priors import Priors, TaskType, default_priors

PathInput = PathEstimate | float | int | tuple[float, float, float] | None


class Status(StrEnum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"

    @classmethod
    def parse(cls, value: str | Status | None) -> Status:
        if isinstance(value, Status):
            return value
        key = (value or "todo").strip().lower().replace(" ", "_").replace("-", "_")
        aliases = {"doing": cls.IN_PROGRESS, "wip": cls.IN_PROGRESS, "inprogress": cls.IN_PROGRESS}
        return aliases.get(key) or cls(key)


@dataclass
class Task:
    """One unit of work.

    ``p`` is the chance the agent's work is accepted. ``agent`` and ``fallback`` are
    path times in working days: a number (median), ``(O, M, P)`` or a
    :class:`PathEstimate`. Anything left as ``None`` is filled from the priors for
    the task's type, and recorded in :attr:`defaults_used`.
    """

    id: str
    name: str = ""
    type: TaskType | str = TaskType.FEATURE
    p: float | None = None
    agent: PathInput = None
    fallback: PathInput = None
    depends_on: list[str] = field(default_factory=list)
    reviewer: str = ""
    status: Status | str = Status.TODO
    rounds: int = 0
    pert: tuple[float, float, float] | None = None
    actual: float | None = None
    priors: Priors | None = field(default=None, repr=False, compare=False)

    # resolved values, set in __post_init__
    agent_path: PathEstimate = field(init=False, repr=False)
    fallback_path: PathEstimate = field(init=False, repr=False)
    p_success: float = field(init=False, repr=False)
    defaults_used: frozenset[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.id = str(self.id).strip()
        if not self.id:
            raise ValueError("a task needs an id")
        self.type = TaskType.parse(self.type)
        self.status = Status.parse(self.status)
        if isinstance(self.depends_on, str):
            self.depends_on = [d for d in (s.strip() for s in self.depends_on.split(";")) if d]
        self.depends_on = list(dict.fromkeys(self.depends_on))
        if self.id in self.depends_on:
            raise ValueError(f"task {self.id} cannot depend on itself")
        if self.rounds < 0:
            raise ValueError("rounds cannot be negative")
        if self.status is Status.DONE and self.actual is not None and self.actual < 0:
            raise ValueError("actual time cannot be negative")

        prior = (self.priors or default_priors())[self.type]
        used = set()
        if self.p is None:
            self.p_success = prior.p
            used.add("p")
        else:
            if not 0 <= self.p <= 1:
                raise ValueError(f"p must be between 0 and 1, got {self.p}")
            self.p_success = float(self.p)
        if self.agent is None:
            self.agent_path = prior.agent
            used.add("agent")
        else:
            if isinstance(self.agent, (int, float)):
                used.add("agent_sigma")
            self.agent_path = make_path(self.agent, prior.agent.sigma)
        if self.fallback is None:
            self.fallback_path = prior.fallback
            used.add("fallback")
        else:
            if isinstance(self.fallback, (int, float)):
                used.add("fallback_sigma")
            self.fallback_path = make_path(self.fallback, prior.fallback.sigma)
        self.defaults_used = frozenset(used)

    # ---- AI-PERT mixture (SRS 6.1) -----------------------------------
    def expected(self) -> float:
        """E[T] = p E[Ts] + (1-p) E[Tf], in working days."""
        p = self.p_success
        return p * self.agent_path.mean + (1 - p) * self.fallback_path.mean

    def between_variance(self) -> float:
        """The p(1-p)(E[Ts]-E[Tf])^2 term: the risk classic PERT cannot show."""
        p = self.p_success
        return p * (1 - p) * (self.agent_path.mean - self.fallback_path.mean) ** 2

    def variance(self) -> float:
        p = self.p_success
        within = p * self.agent_path.variance + (1 - p) * self.fallback_path.variance
        return within + self.between_variance()

    def sd(self) -> float:
        return math.sqrt(self.variance())

    # ---- classic PERT baseline (SRS 6.3) -----------------------------
    def classic(self) -> ClassicEstimate:
        """The user's own three points, else the agent path's, which is what most people give."""
        if self.pert is not None:
            return ClassicEstimate(*self.pert)
        if isinstance(self.agent, tuple):
            return ClassicEstimate(*self.agent)
        m = self.agent_path.median
        return ClassicEstimate(m, m, m)

    # ---- risk flag (FR-06) -------------------------------------------
    def is_high_risk(self) -> bool:
        """p between 30% and 70% and a fallback at least twice the agent path."""
        return (
            0.3 <= self.p_success <= 0.7 and self.fallback_path.median >= 2 * self.agent_path.median
        )

    @property
    def is_done(self) -> bool:
        return self.status is Status.DONE and self.actual is not None
