"""AI-PERT Planner: the v0.1 web app (SRS 7.3: Tasks, Estimate and Forecast screens).

The app only collects inputs and shows results; all modelling is in ``aipert``.
Nothing is stored on a server: the project lives in this browser session and is
saved as CSV.
"""

from __future__ import annotations

import datetime as dt
import io
import warnings
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from aipert import (
    Project,
    Status,
    TaskType,
    advise,
    default_priors,
    forecast,
    read_tasks,
    write_forecast,
)
from aipert.csvio import OPTIONAL_COLUMNS, TASK_COLUMNS, CsvFormatError
from aipert.project import WORKING_WEEKS

COLUMNS = TASK_COLUMNS + OPTIONAL_COLUMNS
SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sprint.csv"
TEXT = {"id", "name", "type", "depends_on", "reviewer", "status"}
NUMERIC = [c for c in COLUMNS if c not in TEXT]

st.set_page_config(page_title="AI-PERT Planner", page_icon="📈", layout="wide")


# ---- state ------------------------------------------------------------------
def normalise(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = None
    df = df[COLUMNS]
    for c in NUMERIC:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("id", "name", "depends_on", "reviewer"):
        df[c] = df[c].fillna("").astype(str)
    df["type"] = df["type"].fillna("other").astype(str)
    df["status"] = df["status"].fillna("todo").astype(str)
    df["rounds"] = df["rounds"].fillna(0).astype(int)
    return df.reset_index(drop=True)


def load_csv(data: bytes | str) -> pd.DataFrame:
    text = data.decode("utf-8-sig") if isinstance(data, bytes) else data
    return normalise(pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False))


def set_tasks(df: pd.DataFrame) -> None:
    st.session_state.tasks_df = normalise(df)
    st.session_state.editor_version = st.session_state.get("editor_version", 0) + 1


if "tasks_df" not in st.session_state:
    set_tasks(load_csv(SAMPLE.read_bytes()))


def to_tasks(df: pd.DataFrame):
    """Validate the table through the library's own CSV reader."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        tasks = read_tasks(io.StringIO(df.to_csv(index=False)))
    return tasks, [str(w.message) for w in caught]


# ---- sidebar: project settings -------------------------------------------------
priors = default_priors()
with st.sidebar:
    st.header("Project")
    project_name = st.text_input("Name", value="Sample sprint")
    start = st.date_input("Start date", value=dt.date.today())
    week = st.radio(
        "Working week",
        list(WORKING_WEEKS),
        format_func={"mon-fri": "Monday–Friday", "sun-thu": "Sunday–Thursday"}.get,
        horizontal=True,
    )
    runs = st.select_slider("Simulation runs", [1_000, 5_000, 10_000, 20_000, 50_000], 10_000)
    seed = st.number_input("Random seed", min_value=0, value=2027, step=1)

    st.header("Data")
    upload = st.file_uploader("Import tasks (CSV)", type="csv")
    if upload is not None and st.session_state.get("last_upload") != upload.file_id:
        try:
            set_tasks(load_csv(upload.getvalue()))
            st.session_state.last_upload = upload.file_id
            st.rerun()
        except Exception as exc:  # shown to the user, never swallowed
            st.error(f"Could not read that file: {exc}")
    if st.button("Load the sample sprint"):
        set_tasks(load_csv(SAMPLE.read_bytes()))
        st.rerun()
    if st.button("Start an empty project"):
        set_tasks(pd.DataFrame(columns=COLUMNS))
        st.rerun()

st.title("AI-PERT Planner")
st.caption(
    "When will this sprint finish, now that AI agents do part of the work? "
    "Each task is estimated as a mix of the agent succeeding and a human fallback."
)
if priors.placeholder:
    st.warning(
        f"Default estimates are **placeholders** (dated {priors.date}), not yet the "
        "research values. Treat forecasts that rely on defaults as illustrations.",
        icon="⚠️",
    )

tab_tasks, tab_estimate, tab_forecast = st.tabs(["1 · Tasks", "2 · Estimate", "3 · Forecast"])

# ---- Tasks screen (FR-01, FR-02) ---------------------------------------------------
with tab_tasks:
    st.subheader("Tasks")
    st.write(
        "One row per task. Leave a path's O and P blank to give a single value in M, or "
        "leave a path empty to use the defaults for the task's type. `depends_on` takes "
        "ids separated by `;`."
    )
    edited = st.data_editor(
        st.session_state.tasks_df,
        key=f"editor_{st.session_state.editor_version}",
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        column_config={
            "id": st.column_config.TextColumn("id", required=True, width="small"),
            "type": st.column_config.SelectboxColumn("type", options=[t.value for t in TaskType]),
            "status": st.column_config.SelectboxColumn("status", options=[s.value for s in Status]),
            "p": st.column_config.NumberColumn("p", min_value=0.0, max_value=1.0, step=0.05),
            "rounds": st.column_config.NumberColumn("rounds", min_value=0, step=1),
        },
    )
    current = normalise(edited)
    st.download_button(
        "Export tasks (CSV)",
        current.to_csv(index=False),
        file_name=f"{project_name or 'project'}-tasks.csv",
        mime="text/csv",
    )

try:
    tasks, fit_warnings = to_tasks(current)
    project = Project(tasks=tasks, start=start, name=project_name, working_week=week, runs=runs)
    problem = None
except (CsvFormatError, ValueError) as exc:
    tasks, fit_warnings, project, problem = [], [], None, str(exc)

if problem:
    for tab in (tab_estimate, tab_forecast):
        with tab:
            st.error(f"Fix the task table first: {problem}")
    st.stop()

for msg in fit_warnings:
    tab_estimate.info(msg, icon="ℹ️")

# ---- Estimate screen (FR-03 to FR-06) ------------------------------------------------
with tab_estimate:
    if not tasks:
        st.info("Add a task on the Tasks screen to estimate it.")
    else:
        rows = []
        for t in tasks:
            c = t.classic()
            rows.append(
                {
                    "id": t.id,
                    "name": t.name,
                    "type": t.type.value,
                    "p": t.p_success,
                    "AI-PERT expected (days)": round(t.expected(), 2),
                    "AI-PERT SD": round(t.sd(), 2),
                    "classic PERT (days)": round(c.expected, 2),
                    "classic SD": round(c.sd, 2),
                    "risk": "⚠ high risk" if t.is_high_risk() else "",
                    "defaults used": ", ".join(sorted(t.defaults_used)) or "none",
                }
            )
        st.subheader("All tasks")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption(
            "High risk: p between 30% and 70% and a fallback at least twice the agent path. "
            f"Defaults come from: {priors.source} (dated {priors.date})."
        )

        st.subheader("Three questions for one task")
        ids = [t.id for t in tasks]
        chosen = st.selectbox("Task", ids, format_func=lambda i: f"{i} · {project.by_id[i].name}")
        t = project.by_id[chosen]
        row = current.index[current["id"] == chosen][0]
        with st.form("three_questions"):
            p = st.slider(
                "a. How likely is the agent to get this right?",
                0.0,
                1.0,
                float(t.p_success),
                0.05,
                help=f"Default for {t.type.value}: {priors[t.type].p:.0%}",
            )
            col1, col2 = st.columns(2)
            agent_m = col1.number_input(
                "b. If it does: days until merged, including review",
                min_value=0.05,
                value=float(round(t.agent_path.median, 2)),
                step=0.25,
            )
            fallback_m = col2.number_input(
                "c. If it does not: days until a human finishes it",
                min_value=0.05,
                value=float(round(t.fallback_path.median, 2)),
                step=0.25,
            )
            rounds = st.number_input("Rework rounds so far", min_value=0, value=t.rounds, step=1)
            st.caption(
                "Changing a path's days replaces it with a single value (its median); "
                "unchanged paths keep their three points. For a three-point estimate, "
                "edit the O and P columns on the Tasks screen."
            )
            if st.form_submit_button("Save estimate"):
                df = current.copy()
                df.loc[row, "p"] = p
                for prefix, new, old in (
                    ("agent", agent_m, t.agent_path.median),
                    ("fallback", fallback_m, t.fallback_path.median),
                ):
                    if round(new, 2) != round(old, 2):
                        cols = [f"{prefix}_o", f"{prefix}_m", f"{prefix}_p"]
                        df.loc[row, cols] = [np.nan, new, np.nan]
                df.loc[row, "rounds"] = rounds
                set_tasks(df)
                st.rerun()

        m1, m2, m3 = st.columns(3)
        m1.metric(
            "AI-PERT expected",
            f"{t.expected():.1f} days",
            f"± {t.sd():.1f}",
            "off",
            delta_arrow="off",
        )
        c = t.classic()
        m2.metric(
            "Classic PERT", f"{c.expected:.1f} days", f"± {c.sd:.1f}", "off", delta_arrow="off"
        )
        share = t.between_variance() / t.variance() if t.variance() else 0.0
        m3.metric("Spread from path uncertainty", f"{share:.0%}")
        advice = advise(t)
        (st.error if advice.reassign else st.caption)(f"Stop rule: {advice.message}")

# ---- Forecast screen (FR-07, FR-08, FR-12, FR-13, FR-18) ----------------------------------
with tab_forecast:
    if not tasks:
        st.info("Add tasks to see a forecast.")
        st.stop()
    result = forecast(project, runs=runs, seed=int(seed))

    st.subheader("When will it finish?")
    c1, c2, c3, c4 = st.columns(4)
    cards = ((c1, 50, "P50 · even odds"), (c2, 80, "P80 · likely"), (c3, 95, "P95 · safe"))
    for col, q, label in cards:
        when = result.date(q).strftime("%d %b %Y")
        col.metric(label, when, f"{result.days(q):.1f} working days", "off", delta_arrow="off")
    c4.metric(
        "Classic PERT says",
        result.classic_date(50).strftime("%d %b %Y"),
        f"{result.classic.mean:.1f} working days",
        "off",
        delta_arrow="off",
    )
    p_classic = result.probability_by(result.classic.mean)
    st.write(
        f"The classic PERT date is met in only **{p_classic:.0%}** of simulated outcomes. "
        f"Classic critical path: {' → '.join(result.classic.critical_path) or '—'}."
    )

    # Distribution chart: bars plus labelled rules, so nothing depends on colour (NFR-08).
    counts, edges = np.histogram(result.finish_days, bins=40)
    hist = pd.DataFrame({"start": edges[:-1], "end": edges[1:], "share": counts / counts.sum()})
    marks = pd.DataFrame(
        [
            {"days": result.days(50), "label": "P50", "kind": "AI-PERT"},
            {"days": result.days(80), "label": "P80", "kind": "AI-PERT"},
            {"days": result.days(95), "label": "P95", "kind": "AI-PERT"},
            {"days": result.classic.mean, "label": "classic PERT", "kind": "classic"},
        ]
    )
    bars = (
        alt.Chart(hist)
        .mark_bar(color="#4C78A8", opacity=0.75)
        .encode(
            x=alt.X("start:Q", title="Working days from start"),
            x2="end:Q",
            y=alt.Y("share:Q", title="Share of simulated outcomes", axis=alt.Axis(format="%")),
            y2=alt.datum(0),
            tooltip=[alt.Tooltip("start:Q", format=".1f"), alt.Tooltip("share:Q", format=".1%")],
        )
    )
    rules = (
        alt.Chart(marks)
        .mark_rule(size=2)
        .encode(
            x="days:Q",
            strokeDash=alt.StrokeDash(
                "kind:N",
                scale=alt.Scale(domain=["AI-PERT", "classic"], range=[[1, 0], [6, 4]]),
                legend=alt.Legend(title=None, orient="top"),
            ),
            tooltip=["label:N", alt.Tooltip("days:Q", format=".1f")],
        )
    )
    labels = (
        alt.Chart(marks)
        .mark_text(align="left", dx=4, dy=-6, baseline="bottom")
        .encode(x="days:Q", y=alt.value(12), text="label:N")
    )
    st.altair_chart((bars + rules + labels).properties(height=320), width="stretch")
    st.caption(
        f"{result.runs:,} simulated sprints, seed {result.seed}. Solid lines are AI-PERT "
        "percentiles; the dashed line is classic PERT."
    )

    st.subheader("Which tasks carry the risk?")
    ranking = pd.DataFrame(
        [
            {
                "id": r.id,
                "name": r.name,
                "share of schedule variance": f"{r.variance_share:.0%}",
                "on the longest path": f"{r.criticality:.0%}",
                "expected (days)": round(r.expected, 2),
                "status": "done" if r.done else ("⚠ high risk" if r.high_risk else ""),
            }
            for r in result.risk_ranking()
        ]
    )
    st.dataframe(ranking, hide_index=True, width="stretch")

    st.subheader("Stop-rule alerts")
    flagged = [a for a in (advise(t) for t in tasks) if a.reassign]
    if flagged:
        for a in flagged:
            st.error(a.message, icon="🛑")
    else:
        st.success("No task has passed its break-even rework round.", icon="✅")

    with st.expander("Assumptions behind this forecast"):
        st.json(result.assumptions)
    st.download_button(
        "Export forecast (CSV)",
        write_forecast(result),
        file_name=f"{project_name or 'project'}-forecast.csv",
        mime="text/csv",
    )
