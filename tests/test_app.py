"""Headless smoke tests for the Streamlit app (skipped if the app extras are absent)."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).parent.parent / "app" / "streamlit_app.py")


@pytest.fixture
def app():
    return AppTest.from_file(APP, default_timeout=60).run()


def test_app_renders_sample_forecast(app):
    assert not app.exception
    assert [t.label for t in app.tabs] == ["1 · Tasks", "2 · Estimate", "3 · Forecast"]
    labels = [m.label for m in app.metric]
    assert {"P50 · even odds", "P80 · likely", "P95 · safe", "Classic PERT says"} <= set(labels)
    assert any("placeholders" in w.value for w in app.warning)


def test_saving_an_estimate_updates_the_task(app):
    app.slider[0].set_value(0.3)
    next(b for b in app.button if b.label == "Save estimate").click().run()
    assert not app.exception
    assert app.session_state.tasks_df.loc[0, "p"] == pytest.approx(0.3)


def test_stop_rule_alert_appears(app):
    rounds = next(n for n in app.number_input if n.label == "Rework rounds so far")
    rounds.set_value(9)
    next(b for b in app.button if b.label == "Save estimate").click().run()
    assert not app.exception
    assert any("reassign" in e.value for e in app.error)


def test_empty_project(app):
    next(b for b in app.button if b.label == "Start an empty project").click().run()
    assert not app.exception
    assert any("Add tasks" in i.value for i in app.info)


def test_saving_keeps_unchanged_three_point_paths(app):
    app.slider[0].set_value(0.7)
    next(b for b in app.button if b.label == "Save estimate").click().run()
    row = app.session_state.tasks_df.loc[0]
    assert (row["agent_o"], row["agent_m"], row["agent_p"]) == (0.5, 1, 2)
    fallback = next(n for n in app.number_input if n.label.startswith("c. "))
    fallback.set_value(4.0)
    next(b for b in app.button if b.label == "Save estimate").click().run()
    row = app.session_state.tasks_df.loc[0]
    assert row["fallback_m"] == 4.0 and row[["fallback_o", "fallback_p"]].isna().all()
