"""CSV import and export (SRS 7.2, FR-02, FR-18; ADR 0002, decision 5).

One row per task. A single path time may be given in the M column with O and P
left blank. ``depends_on`` lists task ids separated by ``;``. The optional
``pert_o/pert_m/pert_p`` columns hold the team's own classic PERT estimate, and
``actual`` holds the real time of a finished task.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from pathlib import Path
from typing import IO

from .priors import Priors
from .simulate import ForecastResult
from .task import Task

TASK_COLUMNS = [
    "id",
    "name",
    "type",
    "depends_on",
    "reviewer",
    "status",
    "p",
    "agent_o",
    "agent_m",
    "agent_p",
    "fallback_o",
    "fallback_m",
    "fallback_p",
    "rounds",
]
OPTIONAL_COLUMNS = ["pert_o", "pert_m", "pert_p", "actual"]
REQUIRED_COLUMNS = ["id"]


class CsvFormatError(ValueError):
    pass


def _num(value: str | None, row: int, col: str) -> float | None:
    value = (value or "").strip()
    if not value:
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise CsvFormatError(f"row {row}: {col} must be a number, got {value!r}") from exc


def _path(row: dict, prefix: str, line: int):
    o, m, p = (_num(row.get(f"{prefix}_{k}"), line, f"{prefix}_{k}") for k in "omp")
    given = [v is not None for v in (o, m, p)]
    if all(given):
        return (o, m, p)
    if m is not None and not given[0] and not given[2]:
        return m
    if not any(given):
        return None
    raise CsvFormatError(f"row {line}: give {prefix} as O, M and P, or as M alone")


def _open(source) -> IO[str]:
    if isinstance(source, (str, Path)):
        return open(source, newline="", encoding="utf-8-sig")
    if isinstance(source, bytes):
        return io.StringIO(source.decode("utf-8-sig"))
    return source


def read_tasks(source, priors: Priors | None = None) -> list[Task]:
    """Read tasks from a path, bytes or text file object."""
    f = _open(source)
    try:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise CsvFormatError(f"missing columns: {missing}")
        reader.fieldnames = header
        tasks = []
        for line, raw in enumerate(reader, start=2):
            row = {k: (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue
            pert = _path(row, "pert", line)
            if pert is not None and not isinstance(pert, tuple):
                raise CsvFormatError(f"row {line}: classic PERT needs all of O, M and P")
            rounds = _num(row.get("rounds"), line, "rounds")
            try:
                tasks.append(
                    Task(
                        id=row["id"],
                        name=row.get("name", ""),
                        type=row.get("type") or "other",
                        depends_on=row.get("depends_on", ""),
                        reviewer=row.get("reviewer", ""),
                        status=row.get("status") or "todo",
                        p=_num(row.get("p"), line, "p"),
                        agent=_path(row, "agent", line),
                        fallback=_path(row, "fallback", line),
                        rounds=int(rounds or 0),
                        pert=pert,
                        actual=_num(row.get("actual"), line, "actual"),
                        priors=priors,
                    )
                )
            except CsvFormatError:
                raise
            except ValueError as exc:
                raise CsvFormatError(f"row {line}: {exc}") from exc
        return tasks
    finally:
        if isinstance(source, (str, Path)):
            f.close()


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _path_cells(value) -> list[str]:
    if value is None:
        return ["", "", ""]
    if isinstance(value, tuple):
        return [_fmt(float(x)) for x in value]
    if isinstance(value, (int, float)):
        return ["", _fmt(float(value)), ""]
    return ["", _fmt(value.median), ""]  # a PathEstimate: keep its median


def write_tasks(tasks: Iterable[Task], target=None) -> str:
    """Write tasks as CSV; returns the text and writes to ``target`` if given."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(TASK_COLUMNS + OPTIONAL_COLUMNS)
    for t in tasks:
        w.writerow(
            [
                t.id,
                t.name,
                t.type.value,
                ";".join(t.depends_on),
                t.reviewer,
                t.status.value,
                _fmt(t.p),
            ]
            + _path_cells(t.agent)
            + _path_cells(t.fallback)
            + [str(t.rounds)]
            + _path_cells(t.pert)
            + [_fmt(t.actual)]
        )
    text = buf.getvalue()
    if target is not None:
        Path(target).write_text(text, encoding="utf-8")
    return text


def write_forecast(result: ForecastResult, target=None) -> str:
    """Export the forecast summary and per-task results (FR-18)."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["# AI-PERT forecast"])
    for k, v in {**result.summary(), **result.assumptions}.items():
        w.writerow([f"# {k}", v])
    w.writerow(
        [
            "id",
            "name",
            "expected_days",
            "sd_days",
            "classic_pert_days",
            "classic_pert_sd",
            "criticality",
            "variance_share",
            "high_risk",
            "done",
            "defaults_used",
        ]
    )
    for r in result.tasks:
        w.writerow(
            [
                r.id,
                r.name,
                f"{r.expected:.3f}",
                f"{r.sd:.3f}",
                f"{r.classic_expected:.3f}",
                f"{r.classic_sd:.3f}",
                f"{r.criticality:.3f}",
                f"{r.variance_share:.3f}",
                r.high_risk,
                r.done,
                ";".join(sorted(r.defaults_used)),
            ]
        )
    text = buf.getvalue()
    if target is not None:
        Path(target).write_text(text, encoding="utf-8")
    return text
