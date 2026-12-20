from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tramatrack.domain.colors import HalfStitch
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

NOW = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


def make_chart(shift: int = 0) -> StitchChart:
    return StitchChart(
        grid=Grid(3, 2, (1.5, 2.5), (31, 3), (30.5, 22), (1, 21.25)),
        colors=(
            ChartColor("Vermelho", (200, 30, 30), "♥", "Anchor", "47"),
            ChartColor("Tecido", (250, 250, 250), "★", fabric=True),
        ),
        cells=((0, 1, 1), (1, 0, shift)),
        halves=(HalfStitch(0, 0, 0), HalfStitch(0, 0, 1)),
    )


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def projects(database: Database) -> SqliteProjectRepository:
    return SqliteProjectRepository(database)


@pytest.fixture
def charts(database: Database) -> SqliteChartRepository:
    return SqliteChartRepository(database)


def test_a_project_without_a_chart_loads_none(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    project = projects.add("Enfeite", NOW)

    assert charts.load(project.id) is None


def test_the_chart_loads_back_as_it_was_saved(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    project = projects.add("Enfeite", NOW)

    charts.save(project.id, make_chart())

    assert charts.load(project.id) == make_chart()


def test_the_chart_survives_reopening_the_database(tmp_path: Path) -> None:
    path = tmp_path / "tramatrack.db"
    with Database.open(path) as database:
        project = SqliteProjectRepository(database).add("Enfeite", NOW)
        SqliteChartRepository(database).save(project.id, make_chart())

    with Database.open(path) as database:
        assert SqliteChartRepository(database).load(project.id) == make_chart()


def test_more_colors_than_a_byte_can_index(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    colors = tuple(ChartColor(f"Cor {i}", (i % 256, 0, 0), "1") for i in range(300))
    chart = StitchChart(
        Grid(2, 1, (0, 0), (20, 0), (20, 10), (0, 10)), colors, ((299, 258),)
    )
    project = projects.add("Grande", NOW)

    charts.save(project.id, chart)

    assert charts.load(project.id) == chart


def test_saving_again_replaces_the_chart(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    project = projects.add("Enfeite", NOW)
    charts.save(project.id, make_chart())

    charts.save(project.id, make_chart(shift=1))

    assert charts.load(project.id) == make_chart(shift=1)


def test_each_project_keeps_its_own_chart(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    first = projects.add("Um", NOW)
    second = projects.add("Dois", NOW)

    charts.save(first.id, make_chart())
    charts.save(second.id, make_chart(shift=1))

    assert charts.load(first.id) == make_chart()
    assert charts.load(second.id) == make_chart(shift=1)


def test_a_duplicate_has_a_copy_of_the_chart(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    source = projects.add("Enfeite", NOW)
    charts.save(source.id, make_chart())

    copy = projects.duplicate(source.id, "Enfeite (cópia)", NOW)

    assert charts.load(copy.id) == make_chart()
    charts.save(copy.id, make_chart(shift=1))
    assert charts.load(source.id) == make_chart()


def test_duplicating_a_project_without_a_chart_works(
    projects: SqliteProjectRepository, charts: SqliteChartRepository
) -> None:
    source = projects.add("Enfeite", NOW)

    copy = projects.duplicate(source.id, "Enfeite (cópia)", NOW)

    assert charts.load(copy.id) is None


def test_deleting_a_project_deletes_its_chart(
    database: Database,
    projects: SqliteProjectRepository,
    charts: SqliteChartRepository,
) -> None:
    project = projects.add("Enfeite", NOW)
    charts.save(project.id, make_chart())

    projects.remove(project.id)

    with database.transaction() as conn:
        for table in ("chart", "chart_color", "chart_half"):
            count = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]  # noqa: S608
            assert count == 0
