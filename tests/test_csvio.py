import io
from pathlib import Path

import pytest

from aipert import Project, Task, forecast, read_tasks, write_forecast, write_tasks
from aipert.csvio import CsvFormatError

EXAMPLE = Path(__file__).parent.parent / "examples" / "sprint.csv"


def test_reads_srs_example():
    tasks = read_tasks(EXAMPLE)
    assert [t.id for t in tasks] == ["A", "B", "C"]
    a, b, c = tasks
    assert a.agent == (0.5, 1, 2) and a.p_success == 0.8
    assert b.depends_on == ["A"] and b.reviewer == "Nadia"
    assert c.agent == 0.5 and c.fallback == 1.5  # single values in the M column
    assert "agent_sigma" in c.defaults_used


def test_round_trip(tmp_path):
    tasks = read_tasks(EXAMPLE)
    tasks[0].pert = (1, 2, 3)
    tasks[1].depends_on = ["A"]
    out = tmp_path / "out.csv"
    text = write_tasks(tasks, out)
    again = read_tasks(out)
    assert write_tasks(again) == text == out.read_text()
    assert again[0].pert == (1, 2, 3)


def test_reads_bytes_and_file_objects():
    data = EXAMPLE.read_bytes()
    assert len(read_tasks(data)) == 3
    assert len(read_tasks(io.StringIO(data.decode()))) == 3


def test_optional_columns_and_defaults():
    text = "id,type,status,actual,pert_o,pert_m,pert_p\nX,docs,done,1.5,1,2,3\nY,,,,,,\n\n"
    x, y = read_tasks(io.StringIO(text))
    assert x.is_done and x.actual == 1.5 and x.pert == (1, 2, 3)
    assert y.type == "other" and y.defaults_used == {"p", "agent", "fallback"}


@pytest.mark.parametrize(
    "text,match",
    [
        ("name\nfoo\n", "missing columns"),
        ("id,p\nA,abc\n", "p must be a number"),
        ("id,agent_o,agent_m\nA,1,2\n", "O, M and P"),
        ("id,pert_m\nA,2\n", "classic PERT"),
        ("id,p\nA,2\n", "row 2"),
    ],
)
def test_format_errors(text, match):
    with pytest.raises(CsvFormatError, match=match):
        read_tasks(io.StringIO(text))


def test_write_path_estimate_keeps_median():
    from aipert import PathEstimate

    t = Task("Z", p=0.5, agent=PathEstimate.from_value(2, 0.3), fallback=4)
    row = write_tasks([t]).splitlines()[1].split(",")
    assert row[8] == "2" and row[11] == "4"


def test_forecast_export(tmp_path):
    result = forecast(Project(tasks=read_tasks(EXAMPLE), start="2027-02-01"), runs=500, seed=1)
    out = tmp_path / "forecast.csv"
    text = write_forecast(result, out)
    assert out.read_text() == text
    assert "# p80_date" in text and "variance_share" in text
    assert text.count("\n") >= 3 + len(result.summary())
