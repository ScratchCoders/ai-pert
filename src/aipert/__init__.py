"""AI-PERT: estimate and forecast software work when AI agents do part of it.

>>> from aipert import Task, Project, forecast
>>> b = Task("B", p=0.4, agent=(1, 2, 4), fallback=(5, 8, 12))
>>> result = forecast(Project(tasks=[b], start="2027-02-01"), runs=1_000, seed=1)
"""

from .csvio import read_tasks, write_forecast, write_tasks
from .distributions import AsymmetricEstimateWarning, PathEstimate
from .pert import ClassicEstimate, ClassicForecast
from .priors import Priors, TaskType, default_priors
from .project import CycleError, Project
from .simulate import ForecastResult, TaskResult, forecast
from .stoprule import StopAdvice, advise, alerts
from .task import Status, Task

__version__ = "0.1.0.dev0"

__all__ = [
    "AsymmetricEstimateWarning",
    "ClassicEstimate",
    "ClassicForecast",
    "CycleError",
    "ForecastResult",
    "PathEstimate",
    "Priors",
    "Project",
    "Status",
    "StopAdvice",
    "Task",
    "TaskResult",
    "TaskType",
    "advise",
    "alerts",
    "default_priors",
    "forecast",
    "read_tasks",
    "write_forecast",
    "write_tasks",
]
