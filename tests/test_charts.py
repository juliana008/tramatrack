from collections.abc import Iterator
from pathlib import Path

import pytest

from tramatrack.application.charts import CreateProjectFromChart, OpenChart
from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import ManageProjects
from tramatrack.domain.grid import Grid
from tramatrack.domain.project import InvalidProjectNameError
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

CHART = StitchChart(
    Grid(2, 1, (0, 0), (20, 0), (20, 10), (0, 10)),
    (ChartColor("Cor 1", (10, 20, 30), "♥"),),
    ((0, 0),),
)


class BrokenCharts(SqliteChartRepository):
    def save(self, project_id: int, chart: StitchChart) -> None:
        raise OSError("disk full")


class World:
    def __init__(self, folder: DataFolder, database: Database) -> None:
        self.folder = folder
        self.files = ProjectChartFiles(folder)
        self.projects_repository = SqliteProjectRepository(database)
        self.projects = ManageProjects(self.projects_repository, self.files)
        self.folders = ManageFolders(
            SqliteFolderRepository(database), self.projects_repository
        )
        self.charts = SqliteChartRepository(database)
        self.create = CreateProjectFromChart(
            self.projects, self.folders, self.files, self.charts
        )


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    folder = DataFolder(tmp_path / "data")
    with Database.open(folder.database_path) as database:
        yield World(folder, database)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "grafico.png"
    path.write_bytes(b"synthetic")
    return path


def test_creates_the_project_with_its_file_and_chart(
    world: World, source: Path
) -> None:
    project = world.create.run("  Enfeite ", None, source, CHART)

    assert project.name == "Enfeite"
    assert OpenChart(world.charts).run(project.id) == CHART
    stored = world.folder.project_chart_path(project.id) / "grafico.png"
    assert stored.read_bytes() == b"synthetic"
    assert source.exists()


def test_puts_the_project_in_the_chosen_folder(world: World, source: Path) -> None:
    natal = world.folders.create("Natal")

    project = world.create.run("Enfeite", natal.id, source, CHART)

    assert world.projects_repository.get(project.id) is not None
    assert world.projects_repository.count_by_folder() == {natal.id: 1}


def test_an_empty_name_creates_nothing(world: World, source: Path) -> None:
    with pytest.raises(InvalidProjectNameError):
        world.create.run("  ", None, source, CHART)

    assert world.projects_repository.names_outside_trash() == set()


def test_a_failure_leaves_no_half_made_project(world: World, source: Path) -> None:
    world.create = CreateProjectFromChart(
        world.projects, world.folders, world.files, BrokenCharts(world.charts._database)
    )

    with pytest.raises(OSError, match="disk full"):
        world.create.run("Enfeite", None, source, CHART)

    assert world.projects_repository.names_outside_trash() == set()
    assert not world.folder.project_chart_path(1).exists()


def test_a_project_without_a_chart_opens_as_none(world: World) -> None:
    project = world.projects.create("Antigo")

    assert OpenChart(world.charts).run(project.id) is None


def test_duplicating_a_project_copies_its_chart(world: World, source: Path) -> None:
    project = world.create.run("Enfeite", None, source, CHART)

    copy = world.projects.duplicate(project.id)

    assert OpenChart(world.charts).run(copy.id) == CHART
