"""Default estimates by task type (FR-05, NFR-04).

Every default carries its source and date so the app can show where it came from.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib import resources
from pathlib import Path

from .distributions import PathEstimate


class TaskType(StrEnum):
    """Task types, aligned with the Phase 2 labelling guide (ADR 0002, decision 3)."""

    FIX = "fix"
    FEATURE = "feature"
    DOCS = "docs"
    REFACTOR = "refactor"
    TEST = "test"
    MAINTENANCE = "maintenance"
    OTHER = "other"

    @classmethod
    def parse(cls, value: str | TaskType | None) -> TaskType:
        if isinstance(value, TaskType):
            return value
        key = (value or "").strip().lower().replace("-", " ").replace("_", " ")
        if not key:
            return cls.OTHER
        aliases = {
            "bug": cls.FIX,
            "bug fix": cls.FIX,
            "bugfix": cls.FIX,
            "documentation": cls.DOCS,
            "doc": cls.DOCS,
            "tests": cls.TEST,
            "testing": cls.TEST,
            "chore": cls.MAINTENANCE,
            "ci": cls.MAINTENANCE,
            "build": cls.MAINTENANCE,
            "perf": cls.REFACTOR,
            "style": cls.REFACTOR,
            "feat": cls.FEATURE,
        }
        if key in aliases:
            return aliases[key]
        try:
            return cls(key)
        except ValueError as exc:
            valid = ", ".join(t.value for t in cls)
            raise ValueError(f"unknown task type {value!r}; use one of: {valid}") from exc


@dataclass(frozen=True)
class TypePrior:
    p: float
    agent: PathEstimate
    fallback: PathEstimate
    remaining_median_hours: tuple[float, ...]


@dataclass(frozen=True)
class Priors:
    source: str
    date: str
    placeholder: bool
    hours_per_day: float
    types: dict[TaskType, TypePrior]

    def __getitem__(self, task_type: TaskType | str) -> TypePrior:
        return self.types[TaskType.parse(task_type)]

    @classmethod
    def from_dict(cls, data: dict) -> Priors:
        types = {}
        for name, d in data["types"].items():
            types[TaskType.parse(name)] = TypePrior(
                p=float(d["p"]),
                agent=PathEstimate.from_value(d["agent"]["median"], d["agent"]["sigma"]),
                fallback=PathEstimate.from_value(d["fallback"]["median"], d["fallback"]["sigma"]),
                remaining_median_hours=tuple(float(h) for h in d["remaining_median_hours"]),
            )
        missing = set(TaskType) - set(types)
        if missing:
            raise ValueError(f"priors are missing task types: {sorted(missing)}")
        return cls(
            source=data["source"],
            date=data["date"],
            placeholder=bool(data.get("placeholder", False)),
            hours_per_day=float(data.get("hours_per_day", 8)),
            types=types,
        )

    @classmethod
    def load(cls, path: str | Path) -> Priors:
        return cls.from_dict(json.loads(Path(path).read_text()))


@cache
def default_priors() -> Priors:
    text = resources.files("aipert.data").joinpath("priors.json").read_text()
    return Priors.from_dict(json.loads(text))
