# ADR 0001: Architecture of the AI-PERT Planner

- Status: accepted
- Date: 2026-12-20
- Backlog: T02

## Context

SRS §3 splits the product into an open-source Python library that does all the
modelling, and a thin web app that collects inputs and shows results. Constraints
(SRS §9): $0 budget, free hosting, Python 3.12, a three-person team, v0.1 by
10 January 2027.

## Decision

| Part | Choice | Why |
|---|---|---|
| Library | `aipert`, pure Python with `numpy` as its only dependency | Researchers can `pip install` it without the app (FR-17) |
| Simulation | One vectorised numpy pass over all runs, task by task in topological order | 50 tasks × 10,000 runs in well under 1 s (NFR-01) |
| App | Streamlit, deployed to Streamlit Community Cloud | Free hosting, Python only, no server-side storage (NFR-03, NFR-10) |
| Storage | None. A project lives in the browser session and is saved as CSV | SRS §7.1 |
| Packaging | `pyproject.toml` with hatchling; `uv` for local environments | Standard and fast |
| Quality | pytest with coverage of at least 85%, ruff, and GitHub Actions on Windows, macOS and Linux | NFR-06, NFR-09 |

### Module layout

| Module | Responsibility | SRS |
|---|---|---|
| `distributions.py` | Lognormal path durations and the three-point fit | 6.2 |
| `priors.py` | Task types, plus default `p`, path times and stop-rule curve per type, each with a source and date | FR-05, NFR-04 |
| `task.py` | `Task`: the mixture's mean and variance, the classic PERT baseline and the risk flag | 6.1, 6.3, FR-01/03/04/06 |
| `pert.py` | Classic PERT estimate and the deterministic critical path | 6.3, FR-08 |
| `project.py` | `Project`: validation, topological order and the working calendar | 7.1 |
| `simulate.py` | `forecast()`: Monte Carlo, P50/P80/P95, criticality and variance share | 6.4, FR-07/09/13 |
| `stoprule.py` | Reassignment advice from rework rounds | 6.5, FR-12 |
| `csvio.py` | CSV import and export | 7.2, FR-02/18 |
| `app/streamlit_app.py` | The Tasks, Estimate and Forecast screens | 7.3 |

## Consequences

- The app holds no model code. Anything the app shows can be reproduced with the
  library alone.
- Reviewer queues (v0.2, FR-10) will add a second simulation pass. The current
  design keeps per-task duration arrays, so queueing can be layered on top.
