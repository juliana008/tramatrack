from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.progress import KeepProgress
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.main_window import MainWindow

NOW = datetime(2026, 12, 23, 14, 5, tzinfo=UTC)
CHART = StitchChart(
    Grid(3, 2, (0, 0), (3, 0), (3, 2), (0, 2)),
    (
        ChartColor("Tecido", (240, 240, 240), "", fabric=True),
        ChartColor("Vermelho", (179, 38, 46), "♥"),
    ),
    ((0, 1, 1), (1, 1, 1)),
)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


def test_changes_are_saved_and_loaded_again(database: Database) -> None:
    project = SqliteProjectRepository(database).add("A", NOW)
    keeper = KeepProgress(SqliteProgressRepository(database), lambda: NOW)
    progress = keeper.open(project.id, CHART)
    progress.set_done(0, 1, True)
    progress.set_done(1, 2, True)

    assert keeper.save(project.id, progress) == NOW
    progress.set_done(0, 1, False)
    keeper.save(project.id, progress)

    assert keeper.open(project.id, CHART).done_cells() == {(1, 2)}


def test_a_failed_save_keeps_the_changes_pending(database: Database) -> None:
    project = SqliteProjectRepository(database).add("A", NOW)
    repository = SqliteProgressRepository(database)
    keeper = KeepProgress(repository, lambda: NOW)
    progress = keeper.open(project.id, CHART)
    progress.set_done(0, 1, True)
    database.close()

    with pytest.raises(Exception, match="closed"):
        keeper.save(project.id, progress)

    assert progress.pending_changes() == ({(0, 1)}, frozenset())


def test_a_duplicate_has_no_stitches_done(database: Database) -> None:
    projects = SqliteProjectRepository(database)
    repository = SqliteProgressRepository(database)
    source = projects.add("A", NOW)
    repository.apply(source.id, [(0, 1)], [])

    copy = projects.duplicate(source.id, "B", NOW)
    assert repository.load(copy.id) == frozenset()
    repository.apply(copy.id, [(1, 1)], [])

    assert repository.load(source.id) == {(0, 1)}
    assert repository.load(copy.id) == {(1, 1)}
    projects.remove(source.id)
    assert repository.load(source.id) == frozenset()


def test_marking_in_the_window_saves_and_shows_the_time(
    qapp: QApplication, database: Database
) -> None:
    project = SqliteProjectRepository(database).add("A", NOW)
    keeper = KeepProgress(SqliteProgressRepository(database), lambda: NOW)
    window = MainWindow(progress_keeper=keeper)
    window._project = project  # noqa: SLF001
    page = window.project_page
    page.resize(900, 600)
    page.show()
    page.show_chart(CHART, keeper.open(project.id, CHART))
    view = page.chart_view

    QTest.mouseClick(
        view.viewport(),
        Qt.MouseButton.LeftButton,
        pos=view.cell_rect(0, 1).center().toPoint(),
    )

    assert SqliteProgressRepository(database).load(project.id) == {(0, 1)}
    assert page.saved_label.text().startswith("Salvo às ")


def test_a_duplicate_can_keep_the_stitches_done(database: Database) -> None:
    projects = SqliteProjectRepository(database)
    repository = SqliteProgressRepository(database)
    source = projects.add("A", NOW)
    repository.apply(source.id, [(0, 1)], [])

    copy = projects.duplicate(source.id, "B", NOW, keep_progress=True)
    repository.apply(copy.id, [(1, 1)], [])

    assert repository.load(copy.id) == {(0, 1), (1, 1)}
    assert repository.load(source.id) == {(0, 1)}
