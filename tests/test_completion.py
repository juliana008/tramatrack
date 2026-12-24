from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.charts import OpenChart
from tramatrack.application.folders import ManageFolders
from tramatrack.application.progress import KeepProgress
from tramatrack.application.projects import ManageProjects
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen


class Answer:
    def __init__(self) -> None:
        self.leave = False
        self.asked: list[tuple[str, int]] = []

    def __call__(self, name: str, total: int) -> bool:
        self.asked.append((name, total))
        return self.leave


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def answer() -> Answer:
    return Answer()


@pytest.fixture
def window(
    qapp: QApplication, database: Database, tmp_path: Path, answer: Answer
) -> Iterator[MainWindow]:
    projects = SqliteProjectRepository(database)
    charts = SqliteChartRepository(database)
    manage = ManageProjects(projects, ProjectChartFiles(DataFolder(tmp_path)))
    project = manage.create("Flor")
    grid = Grid(2, 1, (0, 0), (20, 0), (20, 10), (0, 10))
    color = ChartColor("Vermelho", (200, 0, 0), "x")
    charts.save(project.id, StitchChart(grid, (color,), ((0, 0),)))
    window = MainWindow(
        manage,
        ManageFolders(SqliteFolderRepository(database), projects),
        chart_opener=OpenChart(charts),
        progress_keeper=KeepProgress(SqliteProgressRepository(database)),
    )
    window.project_page.ask_leave_completed = answer  # type: ignore[method-assign]
    window._open_project(project.id)  # noqa: SLF001
    yield window
    window.close()


def mark(qapp: QApplication, window: MainWindow, col: int) -> None:
    view = window.project_page.chart_view
    assert view.progress is not None
    view.progress.toggle(0, col)
    view.marked.emit()
    qapp.processEvents()


def test_finishing_the_chart_is_announced_once(
    qapp: QApplication, window: MainWindow, answer: Answer
) -> None:
    mark(qapp, window, 0)
    assert answer.asked == []

    mark(qapp, window, 1)
    assert answer.asked == [("Flor", 2)]
    assert window.current_screen == Screen.PROJECT

    window.project_page.chart_view.marked.emit()
    qapp.processEvents()
    assert len(answer.asked) == 1


def test_the_notice_can_go_back_to_projects(
    qapp: QApplication, window: MainWindow, answer: Answer
) -> None:
    answer.leave = True

    mark(qapp, window, 0)
    mark(qapp, window, 1)

    assert window.current_screen == Screen.PROJECTS


def test_a_finished_chart_is_not_announced_when_opened(
    qapp: QApplication, window: MainWindow, answer: Answer
) -> None:
    mark(qapp, window, 0)
    mark(qapp, window, 1)
    project_id = window.projects_page.cards[0].project_id

    window.project_page.projects_button.click()
    window._open_project(project_id)  # noqa: SLF001
    qapp.processEvents()

    assert len(answer.asked) == 1
