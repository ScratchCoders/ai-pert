import pytest

from aipert import PathEstimate, Task


def point(m: float) -> PathEstimate:
    """A path with no spread, so only the between-path variance remains."""
    return PathEstimate.from_value(m, 0.0)


@pytest.fixture
def worked_example() -> list[Task]:
    """SRS section 4: three tasks done one after another."""
    return [
        Task("A", p=0.8, agent=point(1), fallback=point(3), pert=(0.5, 1, 2)),
        Task("B", p=0.4, agent=point(2), fallback=point(8), depends_on=["A"], pert=(1, 2, 5)),
        Task(
            "C", p=0.9, agent=point(0.5), fallback=point(1.5), depends_on=["B"], pert=(0.25, 0.5, 1)
        ),
    ]
