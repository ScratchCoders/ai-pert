# Requirements traceability: v0.1

Status as of 2026-12-20. "Tests" lists the test functions that verify each
requirement.

| ID | Requirement (short) | Where | Tests | Status |
|---|---|---|---|---|
| FR-01 | Create, edit and delete tasks | `task.Task`, app *Tasks* screen | `test_task_validation` | ✅ library · ✅ app |
| FR-02 | CSV import and export | `csvio.read_tasks / write_tasks` | `test_csvio.py` | ✅ |
| FR-03 | Estimate from p, agent path and fallback path; one value or three points | `task.Task`, `distributions` | `test_model.py` | ✅ |
| FR-04 | AI-PERT expected time and spread next to classic PERT | `Task.expected/sd/classic` | `test_worked_example_*`, `test_classic_*` | ✅ |
| FR-05 | Pre-fill by task type from the research defaults | `priors.py`, `priors.json` | `test_defaults_*`, `test_priors_*` | ⚠️ values are placeholders |
| FR-06 | Flag high-risk tasks | `Task.is_high_risk` | `test_high_risk_flag` | ✅ |
| FR-07 | Simulate with dependencies; P50/P80/P95 and a chart | `simulate.forecast`, app *Forecast* screen | `test_simulation_*`, `test_percentiles_*` | ✅ |
| FR-08 | Classic PERT and critical path beside AI-PERT | `pert.critical_path` | `test_classic_pert_is_too_optimistic` | ✅ |
| FR-12 | Record rework rounds; stop-rule alert | `stoprule.py`, `Task.rounds` | `test_break_even_*`, `test_advise_and_alerts` | ✅ (curve is a placeholder) |
| FR-13 | Update the forecast as status changes; fix finished tasks at their actual time | `forecast`, `Task.actual` | `test_done_tasks_are_fixed_at_actual_time` | ✅ |
| FR-17 | Every model function in the `aipert` package | `src/aipert` | all | ✅ |
| FR-18 | Export the forecast as CSV | `csvio.write_forecast` | `test_forecast_export` | ✅ |
| NFR-01 | 50 tasks × 10k runs in under 5 s | vectorised `forecast` | `test_performance_50_tasks_10k_runs` | ✅ (about 0.05 s locally) |
| NFR-02 | Closed form agrees with simulation; fits reproduce the inputs | | `test_simulation_agrees_*`, `test_*fit*` | ✅ fit target revised in ADR 0002 §2 |
| NFR-03 | No server-side storage; no tokens stored | app keeps everything in session state | code review | ✅ |
| NFR-04 | Defaults show their source and date | `Priors.source/date`, forecast assumptions | `test_priors_cover_*`, `test_assumptions_are_stated` | ✅ |
| NFR-05 | A fixed seed reproduces the forecast | `forecast(seed=…)` | `test_fixed_seed_is_reproducible` | ✅ |
| NFR-06 | Test coverage of at least 85% | `pyproject.toml` and CI | CI | ✅ (99%) |
| NFR-07 | Quick start in 10 minutes | app's sample project and README | manual | 🟡 to check with a new user |
| NFR-08 | Charts do not rely on colour alone | app: dashed versus solid rules, text labels | manual | ✅ |
| NFR-09 | Python 3.12 on Windows, macOS and Linux | CI matrix | CI | ✅ |
| NFR-10 | $0, MIT licence | | | ✅ |

The v0.2 requirements (FR-09 risk view, FR-10/11 reviewers, FR-14 to FR-16
calibration) are not started. The library already computes FR-09's variance share
and criticality.
