from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from tramatrack.application.progress import KeepProgress, MeasureProgress
from tramatrack.application.projects import ManageProjects
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

NOW = datetime(2026, 12, 23, 14, 5, tzinfo=UTC)
CHART = StitchChart(
    Grid(2, 2, (0, 0), (2, 0), (2, 2), (0, 2)),
    (
        ChartColor("Tecido", (240, 240, 240), "", fabric=True),
        ChartColor("Vermelho", (179, 38, 46), "♥"),
    ),
    ((0, 1), (1, 1)),
)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


def test_the_project_list_shows_the_percent_done(
    database: Database, tmp_path: Path
) -> None:
    repository = SqliteProjectRepository(database)
    charts = SqliteChartRepository(database)
    progress_repository = SqliteProgressRepository(database)
    projects = ManageProjects(
        repository,
        ProjectChartFiles(DataFolder(tmp_path / "data")),
        percent_of=MeasureProgress(charts, progress_repository).percent,
    )
    with_chart = repository.add("Com gráfico", NOW)
    without_chart = repository.add("Sem gráfico", NOW)
    charts.save(with_chart.id, CHART)
    keeper = KeepProgress(progress_repository, lambda: NOW)
    progress = keeper.open(with_chart.id, CHART)
    progress.set_done(0, 1, True)
    keeper.save(with_chart.id, progress)

    percents = {s.project.id: s.percent_done for s in projects.list_projects()}

    assert percents == {with_chart.id: 33, without_chart.id: 0}


def test_without_progress_data_the_percent_is_zero(
    database: Database, tmp_path: Path
) -> None:
    repository = SqliteProjectRepository(database)
    repository.add("A", NOW)
    projects = ManageProjects(
        repository, ProjectChartFiles(DataFolder(tmp_path / "data"))
    )

    assert [s.percent_done for s in projects.list_projects()] == [0]
