import math
import warnings

import numpy as np
import pytest

from aipert import (
    AsymmetricEstimateWarning,
    ClassicEstimate,
    PathEstimate,
    Priors,
    Status,
    Task,
    TaskType,
    default_priors,
)
from aipert.distributions import make_path


# ---- distributions (SRS 6.2, NFR-02) -------------------------------------
def test_three_point_fit_reproduces_symmetric_inputs():
    est = PathEstimate.from_three_point(1, 2, 4)
    assert est.median == pytest.approx(2)
    assert est.quantile(0.05) == pytest.approx(1, rel=0.01)
    assert est.quantile(0.95) == pytest.approx(4, rel=0.01)


def test_mildly_asymmetric_fit_is_close_without_warning():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        est = PathEstimate.from_three_point(5, 8, 12)
    assert est.median == pytest.approx(8)
    assert est.fit_error(5, 12) < 0.05


def test_strongly_asymmetric_fit_warns():
    with pytest.warns(AsymmetricEstimateWarning):
        PathEstimate.from_three_point(1, 2, 10)


@pytest.mark.parametrize("bad", [(0, 1, 2), (2, 1, 3), (1, 3, 2)])
def test_three_point_rejects_bad_order(bad):
    with pytest.raises(ValueError):
        PathEstimate.from_three_point(*bad)


def test_lognormal_moments_match_samples():
    est = PathEstimate.from_value(2.0, 0.5)
    s = est.sample(np.random.default_rng(0), 400_000)
    assert s.mean() == pytest.approx(est.mean, rel=0.01)
    assert s.var() == pytest.approx(est.variance, rel=0.03)


def test_zero_sigma_is_a_point():
    est = PathEstimate.from_value(3, 0)
    assert est.mean == est.median == est.quantile(0.9) == pytest.approx(3)
    assert est.variance == 0


def test_make_path_inputs():
    assert make_path(2, 0.5).median == pytest.approx(2)
    assert make_path((1, 2, 4)).median == pytest.approx(2)
    with pytest.raises(ValueError):
        make_path(2)
    with pytest.raises(ValueError):
        make_path((1, 2))
    with pytest.raises(ValueError):
        PathEstimate.from_value(0, 1)
    with pytest.raises(ValueError):
        PathEstimate(0, -1)
    with pytest.raises(ValueError):
        PathEstimate(float("nan"), 1)


# ---- mixture (SRS 6.1, worked example in SRS 4) ---------------------------
def test_worked_example_expected_and_spread(worked_example):
    a, b, c = worked_example
    assert [round(t.expected(), 2) for t in worked_example] == [1.4, 5.6, 0.6]
    assert [round(t.sd(), 1) for t in worked_example] == [0.8, 2.9, 0.3]
    total_var = sum(t.variance() for t in worked_example)
    assert sum(t.expected() for t in worked_example) == pytest.approx(7.6)
    assert math.sqrt(total_var) == pytest.approx(3.06, abs=0.01)
    assert b.variance() / total_var == pytest.approx(0.92, abs=0.005)


def test_classic_pert_baseline(worked_example):
    classic = [t.classic() for t in worked_example]
    assert sum(c.expected for c in classic) == pytest.approx(3.96, abs=0.01)
    assert math.sqrt(sum(c.sd**2 for c in classic)) == pytest.approx(0.72, abs=0.01)
    with pytest.raises(ValueError):
        ClassicEstimate(3, 2, 1)


def test_classic_falls_back_to_agent_three_points():
    t = Task("X", p=0.5, agent=(1, 2, 4), fallback=6)
    assert t.classic().expected == pytest.approx((1 + 8 + 4) / 6)
    single = Task("Y", p=0.5, agent=2, fallback=6)
    assert single.classic().sd == 0


def test_within_path_spread_adds_variance():
    t = Task("X", p=0.5, agent=(1, 2, 4), fallback=(4, 6, 9))
    assert t.variance() > t.between_variance() > 0


# ---- priors and defaults (FR-05, NFR-04) ----------------------------------
def test_defaults_fill_missing_inputs_and_are_recorded():
    t = Task("D", type="docs")
    prior = default_priors()["docs"]
    assert t.p_success == prior.p
    assert t.agent_path == prior.agent
    assert t.defaults_used == {"p", "agent", "fallback"}
    t2 = Task("E", type="fix", p=0.5, agent=1, fallback=(2, 3, 5))
    assert t2.defaults_used == {"agent_sigma"}


def test_priors_cover_every_task_type_and_are_dated():
    pr = default_priors()
    assert set(pr.types) == set(TaskType)
    assert pr.date and pr.source


def test_priors_missing_type_rejected():
    data = {
        "source": "x",
        "date": "2026-01-01",
        "types": {
            "fix": {
                "p": 0.5,
                "agent": {"median": 1, "sigma": 1},
                "fallback": {"median": 2, "sigma": 1},
                "remaining_median_hours": [1],
            }
        },
    }
    with pytest.raises(ValueError, match="missing task types"):
        Priors.from_dict(data)


def test_priors_load_from_file(tmp_path):
    import json
    from importlib import resources

    text = resources.files("aipert.data").joinpath("priors.json").read_text()
    data = json.loads(text)
    data["types"]["fix"]["p"] = 0.99
    path = tmp_path / "team.json"
    path.write_text(json.dumps(data))
    team = Priors.load(path)
    assert Task("F", type="fix", priors=team).p_success == 0.99


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("bug fix", "fix"),
        ("Feature", "feature"),
        ("chore", "maintenance"),
        ("", "other"),
        ("documentation", "docs"),
    ],
)
def test_task_type_aliases(raw, expected):
    assert TaskType.parse(raw) == expected


def test_unknown_task_type():
    with pytest.raises(ValueError, match="unknown task type"):
        TaskType.parse("spike")


# ---- task validation (FR-01) ---------------------------------------------
def test_task_validation():
    with pytest.raises(ValueError):
        Task("")
    with pytest.raises(ValueError):
        Task("A", depends_on=["A"])
    with pytest.raises(ValueError):
        Task("A", p=1.5)
    with pytest.raises(ValueError):
        Task("A", rounds=-1)
    with pytest.raises(ValueError):
        Task("A", status="done", actual=-1)
    assert Task("A", depends_on="B; C;B").depends_on == ["B", "C"]
    assert Task("A", status="WIP").status is Status.IN_PROGRESS


# ---- high-risk flag (FR-06) -----------------------------------------------
def test_high_risk_flag(worked_example):
    a, b, c = worked_example
    assert b.is_high_risk()
    assert not a.is_high_risk()  # p = 80%
    assert not c.is_high_risk()  # p = 90%
    assert not Task("X", p=0.5, agent=2, fallback=3).is_high_risk()  # fallback < 2x
