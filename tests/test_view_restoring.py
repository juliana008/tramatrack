from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.view_state import KeepViewState
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.view_state import ViewState
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_view_state_repository import (
    SqliteViewStateRepository,
)
from tramatrack.ui.chart_view import ViewMode
from tramatrack.ui.main_window import MainWindow

NOW = datetime(2026, 12, 23, 14, 5, tzinfo=UTC)
SIZE = 60
CHART = StitchChart(
    Grid(SIZE, SIZE, (0, 0), (SIZE, 0), (SIZE, SIZE), (0, SIZE)),
    (
        ChartColor("Tecido", (240, 240, 240), "", fabric=True),
        ChartColor("Vermelho", (179, 38, 46), "♥"),
        ChartColor("Azul", (30, 60, 200), "▲"),
    ),
    tuple(tuple(1 + (row + col) % 2 for col in range(SIZE)) for row in range(SIZE)),
)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


def test_view_state_is_saved_replaced_and_loaded(database: Database) -> None:
    project = SqliteProjectRepository(database).add("A", NOW)
    keeper = KeepViewState(SqliteViewStateRepository(database))
    assert keeper.open(project.id) is None

    keeper.save(project.id, ViewState("symbols", False, 12.5, 3.5, 40.0, 2))
    state = ViewState("original", True)
    keeper.save(project.id, state)

    assert keeper.open(project.id) == state
    keeper.save(project.id, ViewState("symbols", False, 12.5, 3.5, 40.0, 2))
    assert keeper.open(project.id) == ViewState("symbols", False, 12.5, 3.5, 40.0, 2)


def test_removing_the_project_removes_its_view_state(database: Database) -> None:
    projects = SqliteProjectRepository(database)
    project = projects.add("A", NOW)
    repository = SqliteViewStateRepository(database)
    repository.save(project.id, ViewState("symbols"))

    projects.remove(project.id)

    assert repository.load(project.id) is None


def _window(database: Database) -> MainWindow:
    project = SqliteProjectRepository(database).add("A", NOW)
    keeper = KeepViewState(SqliteViewStateRepository(database))
    window = MainWindow(view_keeper=keeper)
    window._project = project  # noqa: SLF001
    window.resize(1000, 700)
    window.show()
    return window


def test_the_view_comes_back_as_it_was_left(
    qapp: QApplication, database: Database
) -> None:
    window = _window(database)
    page = window.project_page
    page.show_chart(CHART)
    page.set_view_mode(ViewMode.SYMBOLS)
    page.color_cards.set_active(2)
    page.chart_view.zoom_by(4)
    page.chart_view.scroll_by(120, 90)
    before = page.view_state()
    window._save_view()  # noqa: SLF001

    saved = SqliteViewStateRepository(database).load(window._project.id)  # type: ignore[union-attr]  # noqa: SLF001
    assert saved == before
    page.show_chart(CHART)
    assert page.chart_view.fitted
    page.show_chart(CHART, None, saved)
    after = page.view_state()

    assert after.mode == "symbols"
    assert after.active_color == 2
    assert not after.fitted
    assert after.cell_size == pytest.approx(before.cell_size)
    assert after.center_col == pytest.approx(before.center_col, abs=0.2)
    assert after.center_row == pytest.approx(before.center_row, abs=0.2)


def test_a_fitted_view_is_restored_fitted(
    qapp: QApplication, database: Database
) -> None:
    page = _window(database).project_page
    page.show_chart(CHART, None, ViewState("original", True))

    assert page.chart_view.fitted
    assert page.chart_view.view_mode is ViewMode.ORIGINAL
    assert page.mode_buttons[ViewMode.ORIGINAL].isChecked()


def test_without_a_saved_view_the_defaults_are_used(
    qapp: QApplication, database: Database
) -> None:
    page = _window(database).project_page
    page.show_chart(CHART, None, ViewState("symbols", True))
    page.show_chart(CHART)

    assert page.chart_view.view_mode is ViewMode.COLOR_SYMBOLS
    assert page.chart_view.active_color is None


def test_opening_a_project_does_not_overwrite_its_saved_view(
    qapp: QApplication, database: Database
) -> None:
    window = _window(database)
    repository = SqliteViewStateRepository(database)
    state = ViewState("symbols", False, 20.0, 30.0, 30.0, 1)
    repository.save(window._project.id, state)  # type: ignore[union-attr]  # noqa: SLF001

    window._view_loading = True  # noqa: SLF001
    window.project_page.show_chart(CHART, None, state)
    window._view_loading = False  # noqa: SLF001

    assert not window._view_save_timer.isActive()  # noqa: SLF001


def test_changing_the_view_saves_it_after_a_rest(
    qapp: QApplication, database: Database
) -> None:
    window = _window(database)
    window.project_page.show_chart(CHART)

    window.project_page.set_view_mode(ViewMode.ORIGINAL)

    assert window._view_save_timer.isActive()  # noqa: SLF001
    window._save_view()  # noqa: SLF001
    saved = SqliteViewStateRepository(database).load(window._project.id)  # type: ignore[union-attr]  # noqa: SLF001
    assert saved is not None
    assert saved.mode == "original"
