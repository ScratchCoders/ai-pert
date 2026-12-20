import datetime as dt
import time

import numpy as np
import pytest

from aipert import CycleError, Project, Task, advise, alerts, forecast
from aipert.stoprule import break_even_round, human_redo_hours


def chain(tasks):
    return Project(tasks=tasks, start="2027-02-01")  # a Monday


# ---- Monte Carlo (FR-07, NFR-02, NFR-05) ----------------------------------
def test_simulation_agrees_with_closed_form_for_a_chain(worked_example):
    for t, (o, m, p) in zip(worked_example, [(0.5, 1, 2), (1, 2, 4), (0.25, 0.5, 1)], strict=True):
        t.agent = (o, m, p)
        t.__post_init__()
    result = forecast(chain(worked_example), runs=400_000, seed=7)
    mean = sum(t.expected() for t in worked_example)
    var = sum(t.variance() for t in worked_example)
    assert result.mean_days == pytest.approx(mean, rel=0.01)
    assert result.finish_days.var() == pytest.approx(var, rel=0.05)


def test_fixed_seed_is_reproducible(worked_example):
    r1 = forecast(chain(worked_example), runs=2_000, seed=42)
    r2 = forecast(chain(worked_example), runs=2_000, seed=42)
    assert np.array_equal(r1.finish_days, r2.finish_days)
    assert r1.summary() == r2.summary()


def test_percentiles_are_ordered(worked_example):
    r = forecast(chain(worked_example), runs=5_000, seed=1)
    assert r.days(50) <= r.days(80) <= r.days(95)
    assert r.p50 <= r.p80 <= r.p95
    assert 0 < r.probability_by(r.days(80)) <= 1


def test_classic_pert_is_too_optimistic(worked_example):
    r = forecast(chain(worked_example), runs=5_000, seed=1)
    assert r.classic.mean == pytest.approx(3.96, abs=0.01)
    assert r.classic.critical_path == ("A", "B", "C")
    assert r.classic.mean < r.mean_days


def test_risk_ranking_puts_task_b_first(worked_example):
    r = forecast(chain(worked_example), runs=5_000, seed=1)
    top = r.risk_ranking()[0]
    assert top.id == "B"
    assert top.variance_share == pytest.approx(0.92, abs=0.01)
    assert sum(t.variance_share for t in r.tasks) == pytest.approx(1)
    assert all(t.criticality == 1 for t in r.tasks)  # a chain: every task is critical


def test_criticality_in_parallel_branches():
    tasks = [
        Task("S", p=1, agent=(0.5, 1, 2), fallback=1),
        Task("LONG", p=1, agent=(8, 10, 12), fallback=1, depends_on=["S"]),
        Task("SHORT", p=1, agent=(0.5, 1, 2), fallback=1, depends_on=["S"]),
        Task("E", p=1, agent=(0.5, 1, 2), fallback=1, depends_on=["LONG", "SHORT"]),
    ]
    r = forecast(Project(tasks=tasks, start="2027-02-01"), runs=3_000, seed=3)
    crit = {t.id: t.criticality for t in r.tasks}
    assert crit["S"] == crit["LONG"] == crit["E"] == 1
    assert crit["SHORT"] == 0
    assert r.classic.critical_path == ("S", "LONG", "E")


def test_done_tasks_are_fixed_at_actual_time(worked_example):
    worked_example[0].status = "done"
    worked_example[0].actual = 2.0
    worked_example[0].__post_init__()
    r = forecast(chain(worked_example), runs=3_000, seed=5)
    a = next(t for t in r.tasks if t.id == "A")
    assert a.done and a.expected == 2.0 and a.sd == 0 and a.variance_share == 0
    assert r.finish_days.min() >= 2.0


def test_empty_project_and_bad_runs():
    r = forecast(Project(tasks=[], start="2027-02-01"), runs=10, seed=0)
    assert r.mean_days == 0 and r.classic.mean == 0
    with pytest.raises(ValueError):
        Project(tasks=[], runs=0)
    with pytest.raises(ValueError):
        forecast(Project(tasks=[]), runs=-1)


def test_assumptions_are_stated(worked_example):
    r = forecast(chain(worked_example), runs=100, seed=0)
    assert r.assumptions["runs"] == 100
    assert r.assumptions["priors_date"]
    assert "lognormal" in r.assumptions["path_model"]


def test_performance_50_tasks_10k_runs():
    """NFR-01: a forecast of 50 tasks with 10,000 runs completes in under 5 s."""
    tasks = [
        Task(f"T{i}", type="feature", depends_on=[f"T{i - 1}"] if i % 5 else []) for i in range(50)
    ]
    project = Project(tasks=tasks, start="2027-02-01")
    t0 = time.perf_counter()
    forecast(project, runs=10_000, seed=0)
    assert time.perf_counter() - t0 < 5.0


# ---- project structure ----------------------------------------------------
def test_project_validation():
    with pytest.raises(ValueError, match="duplicate"):
        Project(tasks=[Task("A"), Task("A")])
    with pytest.raises(ValueError, match="unknown"):
        Project(tasks=[Task("A", depends_on=["Z"])])
    with pytest.raises(CycleError):
        Project(tasks=[Task("A", depends_on=["B"]), Task("B", depends_on=["A"])])
    with pytest.raises(ValueError, match="working_week"):
        Project(tasks=[], working_week="mon-sat")


def test_topological_order_keeps_input_order():
    p = Project(tasks=[Task("C", depends_on=["A"]), Task("A"), Task("B")])
    assert p.order == ["A", "B", "C"]


# ---- calendar ---------------------------------------------------------------
def test_working_days_to_dates_mon_fri():
    p = Project(tasks=[], start="2027-02-01", working_week="mon-fri")  # Monday
    assert p.to_date(0.3) == dt.date(2027, 2, 1)
    assert p.to_date(1) == dt.date(2027, 2, 1)
    assert p.to_date(5) == dt.date(2027, 2, 5)  # Friday
    assert p.to_date(5.1) == dt.date(2027, 2, 8)  # next Monday


def test_working_days_to_dates_sun_thu():
    p = Project(tasks=[], start="2027-02-05", working_week="sun-thu")  # a Friday
    assert p.to_date(1) == dt.date(2027, 2, 7)  # rolls forward to Sunday
    assert p.to_date(6) == dt.date(2027, 2, 14)  # Sun..Thu then Sunday
    assert p.to_dates([1, 2]) == [dt.date(2027, 2, 7), dt.date(2027, 2, 8)]


def test_start_parsing():
    assert Project(tasks=[], start=dt.datetime(2027, 1, 3, 9)).start == dt.date(2027, 1, 3)
    assert Project(tasks=[]).start == dt.date.today()


# ---- stop rule (FR-12) ------------------------------------------------------
def test_break_even_matches_research_examples():
    remaining = (2, 4, 8, 14, 24, 36, 52, 72, 96)
    assert break_even_round(remaining, 8) == 3  # "after round 3 if a person needs 8 hours"
    assert break_even_round(remaining, 24) == 5  # "after round 5 if a day"
    assert break_even_round(remaining, 1000) is None


def test_advise_and_alerts():
    t = Task("B", type="feature", p=0.4, agent=2, fallback=1, rounds=3)
    assert human_redo_hours(t) == pytest.approx(8)
    advice = advise(t)
    assert advice.break_even_round == 3 and advice.reassign
    assert "reassign" in advice.message
    calm = Task("C", type="feature", rounds=1)
    assert not advise(calm, human_hours=8).reassign
    assert "keep going" in advise(calm, human_hours=8).message
    assert "no break-even" in advise(calm, human_hours=1000).message
    assert [a.task_id for a in alerts([t, calm])] == ["B"]
    with pytest.raises(ValueError):
        advise(t, human_hours=0)
    finished = Task("D", rounds=9, status="done", actual=1)
    assert not advise(finished).reassign
