"""A project: tasks, dependencies and a working calendar (SRS 7.1)."""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable
from dataclasses import dataclass, field

import numpy as np

from .task import Task

#: numpy weekmasks run Monday..Sunday.
WORKING_WEEKS = {
    "mon-fri": "1111100",
    "sun-thu": "1111001",
}

DEFAULT_RUNS = 10_000


class CycleError(ValueError):
    """The task dependencies contain a cycle."""


def _parse_date(value: dt.date | str | None) -> dt.date:
    if value is None:
        return dt.date.today()
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    return dt.date.fromisoformat(value)


@dataclass
class Project:
    tasks: list[Task]
    start: dt.date | str | None = None
    name: str = "Untitled project"
    working_week: str = "mon-fri"
    runs: int = DEFAULT_RUNS
    _order: list[str] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.start = _parse_date(self.start)
        if self.working_week not in WORKING_WEEKS:
            raise ValueError(f"working_week must be one of {sorted(WORKING_WEEKS)}")
        if self.runs < 1:
            raise ValueError("runs must be at least 1")
        self.validate()

    # ---- structure ------------------------------------------------------
    @property
    def by_id(self) -> dict[str, Task]:
        return {t.id: t for t in self.tasks}

    def validate(self) -> None:
        ids = [t.id for t in self.tasks]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"duplicate task ids: {dupes}")
        known = set(ids)
        for t in self.tasks:
            unknown = [d for d in t.depends_on if d not in known]
            if unknown:
                raise ValueError(f"task {t.id} depends on unknown tasks: {unknown}")
        self._order = self._topological_order()

    def _topological_order(self) -> list[str]:
        """Kahn's algorithm, keeping the input order among ready tasks."""
        indeg = {t.id: len(t.depends_on) for t in self.tasks}
        children: dict[str, list[str]] = {t.id: [] for t in self.tasks}
        for t in self.tasks:
            for d in t.depends_on:
                children[d].append(t.id)
        ready = [t.id for t in self.tasks if indeg[t.id] == 0]
        order = []
        while ready:
            tid = ready.pop(0)
            order.append(tid)
            for c in children[tid]:
                indeg[c] -= 1
                if indeg[c] == 0:
                    ready.append(c)
        if len(order) != len(self.tasks):
            stuck = sorted(set(indeg) - set(order))
            raise CycleError(f"dependency cycle among tasks: {stuck}")
        return order

    @property
    def order(self) -> list[str]:
        return list(self._order)

    # ---- calendar -------------------------------------------------------
    @property
    def weekmask(self) -> str:
        return WORKING_WEEKS[self.working_week]

    def to_date(self, working_days: float) -> dt.date:
        """The calendar date on which work of ``working_days`` length ends.

        Work starts at the beginning of the first working day on or after ``start``;
        1 working day of work ends on that same day.
        """
        offset = max(math.ceil(working_days - 1e-9) - 1, 0)
        d = np.busday_offset(self.start, offset, roll="forward", weekmask=self.weekmask)
        return d.astype(dt.date)

    def to_dates(self, working_days: Iterable[float]) -> list[dt.date]:
        return [self.to_date(d) for d in working_days]
