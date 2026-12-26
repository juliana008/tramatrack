"""A 300 x 300 chart stays smooth to see and immediate to mark (RNF07).

The time limits are several times what the screen takes on a common computer,
so a slow or busy CI machine does not fail them; they catch a screen that has
become much slower. What does not depend on the machine is checked apart: a
marked stitch repaints only the cells around it.
"""

import random
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.progress import KeepProgress
from tramatrack.application.projects import ManageProjects
from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.chart_view import ChartView
from tramatrack.ui.screens import ProjectPage

SIDE = 300
OPEN_LIMIT = 3.0
PAINT_LIMIT = 0.3
MARK_LIMIT = 0.1
"""Time limits, in seconds."""
ZOOMS = (4.0, 6.0, 10.0, 40.0)
"""Cell sizes with only crosses, with the most symbols, usual and close up."""


def _big_chart() -> StitchChart:
    """A synthetic 300 x 300 chart with 20 colors spread at random."""
    random_colors = random.Random(65)
    colors = tuple(
        ChartColor(f"Cor {symbol}", (12 * index, 250 - 12 * index, 120), symbol)
        for index, symbol in enumerate("★♥●■▲◆✚✖○□△◇♣♠☀☂♪♫✿❀")
    )
    cells = tuple(
        tuple(random_colors.randrange(len(colors)) for _ in range(SIDE))
        for _ in range(SIDE)
    )
    grid = Grid(SIDE, SIDE, (0, 0), (SIDE, 0), (SIDE, SIDE), (0, SIDE))
    return StitchChart(grid, colors, cells)


def _all_stitches() -> list[tuple[int, int]]:
    return [(row, col) for row in range(SIDE) for col in range(SIDE)]


def _fastest(action: Callable[[], object], times: int = 5) -> float:
    """Seconds of the fastest run, which a busy machine disturbs the least."""
    runs = []
    for _ in range(times):
        start = time.perf_counter()
        action()
        QApplication.processEvents()
        runs.append(time.perf_counter() - start)
    return min(runs)


@pytest.fixture
def page(qapp: QApplication) -> Iterator[ProjectPage]:
    widget = ProjectPage()
    # A large window shows the most cells at once.
    widget.resize(1920, 1040)
    widget.show()
    qapp.processEvents()
    yield widget
    widget.close()


def _zoom(view: ChartView, size: float) -> None:
    view.restore_view(False, size, SIDE / 2, SIDE / 2)
    QApplication.processEvents()


def _click_middle(view: ChartView) -> None:
    QTest.mouseClick(
        view.viewport(),
        Qt.MouseButton.LeftButton,
        pos=view.viewport().rect().center(),
    )


def test_opening_a_big_chart_is_quick(page: ProjectPage) -> None:
    chart, done = _big_chart(), _all_stitches()

    seconds = _fastest(
        lambda: page.show_chart(chart, StitchProgress(chart, done)), times=3
    )

    assert seconds < OPEN_LIMIT


@pytest.mark.parametrize("done", [False, True], ids=["nothing done", "all done"])
def test_zoom_and_pan_of_a_big_chart_are_smooth(page: ProjectPage, done: bool) -> None:
    chart = _big_chart()
    page.show_chart(chart, StitchProgress(chart, _all_stitches() if done else []))
    view = page.chart_view

    for size in ZOOMS:
        _zoom(view, size)
        assert _fastest(view.viewport().repaint) < PAINT_LIMIT, f"paint at {size}"
        assert _fastest(lambda: view.scroll_by(7, 7)) < PAINT_LIMIT, f"pan at {size}"

    _zoom(view, 10)
    assert _fastest(view.zoom_in) < PAINT_LIMIT
    assert _fastest(view.zoom_out) < PAINT_LIMIT


def test_marking_on_a_big_chart_is_immediate(page: ProjectPage, tmp_path: Path) -> None:
    chart = _big_chart()
    with Database.open(tmp_path / "tramatrack.db") as database:
        projects = ManageProjects(
            SqliteProjectRepository(database),
            ProjectChartFiles(DataFolder(tmp_path)),
        )
        project = projects.create("Grande")
        keeper = KeepProgress(SqliteProgressRepository(database))
        view = page.chart_view
        page.show_chart(chart, StitchProgress(chart, _all_stitches()))
        progress = view.progress
        assert progress is not None
        view.marked.connect(lambda: keeper.save(project.id, progress))

        for size in ZOOMS:
            _zoom(view, size)
            assert _fastest(lambda: _click_middle(view)) < MARK_LIMIT, f"at {size}"
        # The clicks at the four zooms are an even number: all done again.
        assert progress.done_count == SIDE * SIDE


def test_a_marked_stitch_repaints_only_the_cells_around_it(
    page: ProjectPage, monkeypatch: pytest.MonkeyPatch
) -> None:
    painted: list[int] = []
    paint = ChartView._paint_stitches

    def count_cells(
        view: ChartView,
        painter: QPainter,
        origin: object,
        rows: tuple[int, int],
        cols: tuple[int, int],
    ) -> None:
        painted.append((rows[1] - rows[0]) * (cols[1] - cols[0]))
        paint(view, painter, origin, rows, cols)  # type: ignore[arg-type]

    monkeypatch.setattr(ChartView, "_paint_stitches", count_cells)
    page.show_chart(_big_chart())
    view = page.chart_view
    _zoom(view, 10)
    point: QPoint = view.viewport().rect().center()
    view.setFocus()
    QApplication.processEvents()
    painted.clear()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    QApplication.processEvents()

    assert painted
    assert max(painted) <= 16
