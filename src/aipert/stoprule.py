"""When to stop the agent and reassign a task (SRS 6.5, FR-12; ADR 0002, decision 1).

For each rework round k the priors give R(k): the *median* remaining time, in hours,
if the agent keeps going after round k. The rule recommends reassigning at the
first round where R(k) >= H, the time a human needs to do the task from scratch.
"""

from __future__ import annotations

from dataclasses import dataclass

from .priors import Priors, default_priors
from .task import Task


@dataclass(frozen=True)
class StopAdvice:
    task_id: str
    rounds: int
    human_hours: float
    break_even_round: int | None
    reassign: bool

    @property
    def message(self) -> str:
        if self.break_even_round is None:
            return f"{self.task_id}: keep going; no break-even round within the priors."
        if self.reassign:
            return (
                f"{self.task_id}: reassign. After round {self.rounds}, letting the agent "
                f"continue is expected to take longer than a human's {self.human_hours:g} h "
                f"(break-even at round {self.break_even_round})."
            )
        return (
            f"{self.task_id}: keep going; reassign if it reaches round "
            f"{self.break_even_round} (now {self.rounds})."
        )


def human_redo_hours(task: Task, priors: Priors | None = None) -> float:
    """Default H: the fallback path's median, converted to hours."""
    priors = priors or task.priors or default_priors()
    return task.fallback_path.median * priors.hours_per_day


def break_even_round(remaining_hours: tuple[float, ...], human_hours: float) -> int | None:
    """First round k (1-based) with R(k) >= H, or ``None`` if there is none."""
    for k, r in enumerate(remaining_hours, start=1):
        if r >= human_hours:
            return k
    return None


def advise(
    task: Task, human_hours: float | None = None, priors: Priors | None = None
) -> StopAdvice:
    priors = priors or task.priors or default_priors()
    h = human_hours if human_hours is not None else human_redo_hours(task, priors)
    if h <= 0:
        raise ValueError("human redo time must be greater than 0")
    k = break_even_round(priors[task.type].remaining_median_hours, h)
    reassign = k is not None and task.rounds >= k and not task.is_done
    return StopAdvice(task.id, task.rounds, h, k, reassign)


def alerts(tasks: list[Task], priors: Priors | None = None) -> list[StopAdvice]:
    """Stop-rule advice for every task that should be reassigned now."""
    return [a for a in (advise(t, priors=priors) for t in tasks) if a.reassign]
