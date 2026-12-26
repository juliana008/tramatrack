from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.progress import KeepProgress
from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.chart_view import ChartView, ViewMode, cell_rgb
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import ProjectPage

NOW = datetime(2026, 12, 23, 14, 5, tzinfo=UTC)
COLORS = (
    ChartColor("Tecido", (240, 240, 240), "", fabric=True),
    ChartColor("Branco", (247, 245, 240), "★"),
    ChartColor("Vermelho", (179, 38, 46), "♥"),
)
SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL = Qt.KeyboardModifier.ControlModifier


def _chart(cols: int = 12, rows: int = 6) -> StitchChart:
    cells = tuple(
        tuple((row * cols + col) % len(COLORS) for col in range(cols))
        for row in range(rows)
    )
    grid = Grid(cols, rows, (0, 0), (cols, 0), (cols, rows), (0, rows))
    return StitchChart(grid, COLORS, cells)


def _at(view: ChartView, row: int, col: int) -> QPoint:
    return view.cell_rect(row, col).center().toPoint()


def _page() -> ProjectPage:
    page = ProjectPage()
    page.resize(1000, 600)
    page.show()
    page.show_chart(_chart())
    return page


def _progress(view: ChartView) -> StitchProgress:
    progress = view.progress
    assert progress is not None
    return progress


def test_undo_and_redo_one_stitch() -> None:
    progress = StitchProgress(_chart())
    assert not progress.can_undo
    assert progress.undo() == []

    progress.toggle(0, 1)

    assert progress.can_undo and not progress.can_redo
    assert progress.undo() == [(0, 1)]
    assert not progress.is_done(0, 1)
    assert progress.can_redo and not progress.can_undo
    assert progress.redo() == [(0, 1)]
    assert progress.is_done(0, 1)
    assert progress.redo() == []


def test_a_step_gathers_many_changes_and_keeps_the_counts() -> None:
    progress = StitchProgress(_chart(), done=[(0, 4)])

    progress.begin_step()
    progress.set_done(0, 1, True)
    progress.set_done(0, 2, True)
    progress.set_done(0, 4, False)
    progress.end_step()
    progress.toggle(0, 5)

    assert set(progress.undo()) == {(0, 5)}
    assert set(progress.undo()) == {(0, 1), (0, 2), (0, 4)}
    assert progress.done_cells() == {(0, 4)}
    assert progress.count_all().done == 1
    assert progress.count_of_color(2).done == 0
    progress.redo()
    assert progress.done_cells() == {(0, 1), (0, 2)}


def test_an_area_is_one_step() -> None:
    progress = StitchProgress(_chart())

    changed = progress.set_area((0, 0), (1, 3), True)

    assert set(progress.undo()) == set(changed)
    assert progress.done_count == 0
    assert not progress.can_undo


def test_a_step_that_changes_nothing_is_dropped() -> None:
    progress = StitchProgress(_chart())

    progress.begin_step()
    progress.set_done(0, 1, True)
    progress.set_done(0, 1, False)
    progress.end_step()
    progress.begin_step()
    progress.end_step()

    assert not progress.can_undo


def test_a_new_change_drops_the_steps_to_redo() -> None:
    progress = StitchProgress(_chart())
    progress.toggle(0, 1)
    progress.undo()

    progress.toggle(0, 2)

    assert not progress.can_redo
    assert progress.redo() == []


def test_undo_closes_the_open_step_first() -> None:
    progress = StitchProgress(_chart())
    progress.begin_step()
    progress.set_done(0, 1, True)
    progress.set_done(0, 2, True)

    assert progress.can_undo
    assert set(progress.undo()) == {(0, 1), (0, 2)}
    assert progress.done_count == 0


def test_undo_leaves_the_change_pending_for_the_save() -> None:
    progress = StitchProgress(_chart())
    progress.toggle(0, 1)
    progress.mark_saved()

    progress.undo()

    assert progress.pending_changes() == (frozenset(), {(0, 1)})
    progress.redo()
    assert progress.pending_changes() == ({(0, 1)}, frozenset())


def test_a_whole_drag_is_one_step_in_the_view(qapp: QApplication) -> None:
    page = _page()
    view = page.chart_view
    progress = _progress(view)
    viewport = view.viewport()
    QTest.mouseClick(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 1, 1))
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    QTest.mouseMove(viewport, _at(view, 0, 2))
    QTest.mouseMove(viewport, _at(view, 0, 4))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 4))
    emitted: list[int] = []
    view.marked.connect(lambda: emitted.append(1))

    view.undo()

    assert progress.done_cells() == {(1, 1)}
    assert emitted == [1]
    color = _chart().colors[2]
    expected = cell_rgb(color, ViewMode.COLOR_SYMBOLS, False, False)
    assert view._image.pixelColor(2, 0).getRgb()[:3] == expected  # noqa: SLF001
    view.redo()
    assert progress.done_cells() == {(1, 1), (0, 1), (0, 2), (0, 4)}
    assert emitted == [1, 1]


def test_an_area_is_one_step_in_the_view(qapp: QApplication) -> None:
    page = _page()
    view = page.chart_view
    viewport = view.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, SHIFT, pos=_at(view, 0, 0))
    QTest.mouseMove(viewport, _at(view, 2, 5))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, SHIFT, pos=_at(view, 2, 5))
    assert _progress(view).done_count > 0

    view.undo()

    assert _progress(view).done_count == 0


def test_undo_during_a_drag_ends_it(qapp: QApplication) -> None:
    page = _page()
    view = page.chart_view
    viewport = view.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    QTest.mouseMove(viewport, _at(view, 0, 2))

    view.undo()
    QTest.mouseMove(viewport, _at(view, 0, 4))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 4))

    assert _progress(view).done_count == 0


def test_header_buttons_follow_the_history(qapp: QApplication) -> None:
    page = _page()
    view = page.chart_view
    assert page.undo_button.accessibleName() == "Desfazer"
    assert page.redo_button.accessibleName() == "Refazer"
    assert page.undo_button.size().width() == 44
    assert page.undo_button.size().height() == 40
    assert not page.undo_button.isEnabled()
    assert not page.redo_button.isEnabled()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    assert page.undo_button.isEnabled()
    assert not page.redo_button.isEnabled()

    page.undo_button.click()
    assert not _progress(view).is_done(0, 1)
    assert not page.undo_button.isEnabled()
    assert page.redo_button.isEnabled()

    page.redo_button.click()
    assert _progress(view).is_done(0, 1)
    assert page.undo_button.isEnabled()
    assert not page.redo_button.isEnabled()


def test_ctrl_z_and_ctrl_y_undo_and_redo_wherever_the_focus_is(
    qapp: QApplication,
) -> None:
    page = _page()
    view = page.chart_view
    assert page.undo_shortcut.key() == QKeySequence("Ctrl+Z")
    assert page.redo_shortcut.key() == QKeySequence("Ctrl+Y")
    page.activateWindow()
    assert QTest.qWaitForWindowActive(page)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))

    QTest.keyClick(view, Qt.Key.Key_Z, CTRL)
    assert not _progress(view).is_done(0, 1)
    QTest.keyClick(page.fabric_buttons["raw"], Qt.Key.Key_Y, CTRL)
    assert _progress(view).is_done(0, 1)


def test_a_new_chart_starts_without_history(qapp: QApplication) -> None:
    page = _page()
    view = page.chart_view
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))

    page.show_chart(_chart())

    assert not page.undo_button.isEnabled()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


def test_undo_and_redo_are_saved(qapp: QApplication, database: Database) -> None:
    project = SqliteProjectRepository(database).add("A", NOW)
    repository = SqliteProgressRepository(database)
    keeper = KeepProgress(repository, lambda: NOW)
    window = MainWindow(progress_keeper=keeper)
    window._project = project  # noqa: SLF001
    page = window.project_page
    page.resize(1000, 600)
    page.show()
    chart = _chart()
    page.show_chart(chart, keeper.open(project.id, chart))
    view = page.chart_view
    viewport = view.viewport()
    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    QTest.mouseMove(viewport, _at(view, 0, 2))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    assert repository.load(project.id) == {(0, 1), (0, 2)}

    view.undo()
    assert repository.load(project.id) == frozenset()
    view.redo()
    assert repository.load(project.id) == {(0, 1), (0, 2)}
