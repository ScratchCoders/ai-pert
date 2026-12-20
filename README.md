# AI-PERT Planner

**When will this sprint finish, now that AI coding agents do part of the work?**

Classic estimates (story points, single numbers, PERT's three-point estimate)
assume each task has one most-likely duration. A task handed to an AI agent
instead follows one of three paths: the agent **succeeds**, a human **rescues** its
work, or the attempt is **abandoned** and a human redoes it. These paths can differ
by a factor of ten. AI-PERT estimates every task as a mixture of these paths. It
forecasts the finish date as a range (P50 / P80 / P95), alongside what classic
PERT would have said, and tells you when to stop an agent and reassign the task.

This repository holds:

- **`aipert`**, an open-source Python library that does all the modelling.
- **The AI-PERT Planner**, a thin Streamlit app that collects inputs and shows
  results.

> ⚠️ **Development status.** v0.1 prototype, in progress, due 10 January 2027. The
> default priors in `src/aipert/data/priors.json` are **placeholders** until they
> are replaced with the AIDev v5 fits (see [ADR 0002](docs/decisions/0002-spec-gap-resolutions.md)).

## Quick start

```bash
uv venv --python 3.12 && source .venv/bin/activate
uv pip install -e ".[app]" pytest pytest-cov ruff
pytest                                   # tests, with coverage of at least 85%
streamlit run app/streamlit_app.py       # the web app
```

## Using the library

```python
from aipert import Task, Project, forecast, advise

a = Task("A", p=0.8, agent=(0.5, 1, 2), fallback=(2, 3, 5))
b = Task("B", p=0.4, agent=(1, 2, 4), fallback=(5, 8, 12), depends_on=["A"])
c = Task("C", type="docs", p=0.9, agent=0.5, fallback=1.5, depends_on=["B"])

b.expected(), b.sd()  # working days
result = forecast(Project(tasks=[a, b, c], start="2027-02-01"), runs=10_000, seed=1)
result.p50, result.p80, result.p95  # finish dates
result.classic.mean  # what classic PERT says
result.risk_ranking()[0].id  # 'B': the task carrying most of the risk
advise(b).message  # stop-rule advice from rework rounds
```

Each path time can be:

- a three-point estimate `(O, M, P)`, read as the 5th percentile, median and 95th
  percentile of a lognormal;
- a single number (the median), with its spread taken from the priors;
- left out, in which case `p` and both paths come from the priors for the task's
  type. Every default used is recorded in `task.defaults_used`.

## The model in two formulas

For a task that the agent completes with probability *p*:

```
E[T]   = p·E[Ts] + (1−p)·E[Tf]
Var[T] = p·Var[Ts] + (1−p)·Var[Tf] + p(1−p)·(E[Ts] − E[Tf])²
```

The last term is the risk classic PERT cannot show. It is largest when *p* is near
50% and the two paths differ a lot.

## CSV format

One row per task. See [`examples/sprint.csv`](examples/sprint.csv).

```
id,name,type,depends_on,reviewer,status,p,agent_o,agent_m,agent_p,fallback_o,fallback_m,fallback_p,rounds
```

- Optional columns: `pert_o, pert_m, pert_p` (your own classic PERT estimate) and
  `actual` (the real time for a `done` task).
- `depends_on` lists task ids separated by `;`.
- Task types: `fix, feature, docs, refactor, test, maintenance, other`.

## Documents

- [ADR 0001: Architecture](docs/decisions/0001-architecture.md)
- [ADR 0002: Resolving gaps between the SRS and the research results](docs/decisions/0002-spec-gap-resolutions.md)
- [Requirements traceability](docs/traceability.md)

## Licence

MIT
