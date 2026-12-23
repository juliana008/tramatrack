from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_view import (
    ChartView,
    ViewMode,
    chart_image,
    dim_color,
    done_color,
)

COLORS = (
    ChartColor("Tecido", (240, 240, 240), "", fabric=True),
    ChartColor("Branco", (247, 245, 240), "★"),
    ChartColor("Vermelho", (179, 38, 46), "♥"),
)


def _chart(cols: int = 12, rows: int = 6) -> StitchChart:
    cells = tuple(
        tuple((row * cols + col) % len(COLORS) for col in range(cols))
        for row in range(rows)
    )
    grid = Grid(cols, rows, (0, 0), (cols, 0), (cols, rows), (0, rows))
    return StitchChart(grid, COLORS, cells)


def _view() -> ChartView:
    view = ChartView()
    view.resize(600, 400)
    view.show()
    view.set_chart(_chart())
    return view


def _at(view: ChartView, row: int, col: int) -> QPoint:
    return view.cell_rect(row, col).center().toPoint()


def test_progress_toggles_a_stitch_and_never_marks_fabric() -> None:
    progress = StitchProgress(_chart())

    assert progress.toggle(0, 1) is True
    assert progress.is_done(0, 1)
    assert progress.toggle(0, 1) is False
    assert not progress.is_done(0, 1)
    assert progress.toggle(0, 0) is None
    assert progress.set_done(0, 0, True) is False
    assert progress.set_done(99, 0, True) is False
    assert progress.done_count == 0


def test_set_done_reports_whether_it_changed() -> None:
    progress = StitchProgress(_chart())

    assert progress.set_done(0, 1, True) is True
    assert progress.set_done(0, 1, True) is False
    assert progress.done_cells() == {(0, 1)}


def test_done_color_is_mixed_with_the_light_background() -> None:
    assert done_color((0, 0, 0)) == (188, 186, 182)


def test_chart_image_washes_out_done_stitches(qapp: QApplication) -> None:
    chart = _chart()
    progress = StitchProgress(chart)
    progress.set_done(0, 2, True)

    image = chart_image(chart, ViewMode.COLOR_SYMBOLS, progress)

    assert image.pixelColor(2, 0) == QColor(*done_color((179, 38, 46)))
    assert image.pixelColor(5, 0) == QColor(*(179, 38, 46))
    symbols = chart_image(chart, ViewMode.SYMBOLS, progress)
    assert symbols.pixelColor(2, 0) == QColor("#FBF8F3")
    assert symbols.pixelColor(5, 0) == QColor("#FFFFFF")


def test_click_marks_then_unmarks(qapp: QApplication) -> None:
    view = _view()
    changes: list[None] = []
    view.marked.connect(lambda: changes.append(None))
    progress = view.progress
    assert progress is not None

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    assert progress.is_done(0, 2)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    assert not progress.is_done(0, 2)
    assert len(changes) == 2


def test_click_on_fabric_marks_nothing(qapp: QApplication) -> None:
    view = _view()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 0))

    assert view.progress is not None
    assert view.progress.done_count == 0


def test_drag_applies_the_first_cells_new_value(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    progress.set_done(0, 4, True)
    viewport = view.viewport()

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    QTest.mouseMove(viewport, _at(view, 0, 2))
    QTest.mouseMove(viewport, _at(view, 0, 3))
    QTest.mouseMove(viewport, _at(view, 0, 4))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 4))

    assert progress.done_cells() == {(0, 1), (0, 2), (0, 4)}

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 4))
    QTest.mouseMove(viewport, _at(view, 0, 2))
    QTest.mouseMove(viewport, _at(view, 0, 1))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))

    assert progress.done_count == 0


def test_moving_without_a_button_marks_nothing(qapp: QApplication) -> None:
    view = _view()

    QTest.mouseMove(view.viewport(), _at(view, 0, 2))
    QTest.mouseMove(view.viewport(), _at(view, 0, 5))

    assert view.progress is not None
    assert view.progress.done_count == 0


def test_view_paints_done_stitches_and_keeps_them_across_modes(
    qapp: QApplication,
) -> None:
    view = _view()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    view.set_view_mode(ViewMode.ORIGINAL)

    assert view.progress is not None
    assert view.progress.is_done(0, 2)
    image = view.viewport().grab().toImage()
    done = _at(view, 0, 2)
    other = _at(view, 0, 5)
    assert image.pixelColor(done.x() + 8, done.y() - 8) != QColor(179, 38, 46)
    assert image.pixelColor(other.x() + 8, other.y() - 8) == QColor(179, 38, 46)


def test_progress_tells_what_is_pending_until_it_is_saved() -> None:
    progress = StitchProgress(_chart(), [(0, 1), (0, 0)])

    assert progress.done_cells() == {(0, 1)}
    assert progress.pending_changes() == (frozenset(), frozenset())
    progress.set_done(0, 2, True)
    progress.set_done(0, 1, False)
    assert progress.pending_changes() == ({(0, 2)}, {(0, 1)})
    progress.mark_saved()
    assert progress.pending_changes() == (frozenset(), frozenset())


def test_done_stitch_has_a_diagonal_line_and_no_symbol_in_symbols_mode(
    qapp: QApplication,
) -> None:
    view = _view()
    view.set_view_mode(ViewMode.SYMBOLS)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    view.set_view_mode(ViewMode.SYMBOLS)

    image = view.viewport().grab().toImage()
    rect = view.cell_rect(0, 2)
    left, top = int(rect.left()), int(rect.top())
    size = int(rect.width())
    background = QColor("#FBF8F3")
    inside = [
        image.pixelColor(left + dx, top + dy)
        for dx in range(3, size - 3)
        for dy in range(3, size - 3)
    ]
    assert image.pixelColor(left + 3, top + 3) == background
    assert any(pixel != background for pixel in inside)


def test_fast_drag_marks_the_cells_it_jumps_over(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    viewport = view.viewport()
    emitted: list[int] = []
    view.marked.connect(lambda: emitted.append(1))

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 1, 1))
    QTest.mouseMove(viewport, _at(view, 1, 8))
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 1, 8))

    stitches = {(1, c) for c in range(1, 9) if progress.can_mark(1, c)}
    assert progress.done_cells() == stitches
    assert len(emitted) == 2


def test_chart_image_fades_the_other_colors_but_not_fabric(
    qapp: QApplication,
) -> None:
    chart = _chart()

    image = chart_image(chart, ViewMode.COLOR_SYMBOLS, active=2)

    assert image.pixelColor(2, 0) == QColor(179, 38, 46)
    assert image.pixelColor(1, 0) == QColor(*dim_color((247, 245, 240)))
    assert image.pixelColor(0, 0) == QColor("#E9E2D4")
    assert chart_image(chart, active=None) == chart_image(chart)


def test_active_color_fades_the_others_and_keeps_marking(qapp: QApplication) -> None:
    view = _view()
    plain = view.cell_size

    view.set_active_color(2)

    assert view.active_color == 2
    assert view._image.pixelColor(1, 0) == QColor(*dim_color((247, 245, 240)))
    assert view.cell_size == plain
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 1))
    assert view.progress is not None and view.progress.is_done(0, 1)
    assert view._image.pixelColor(1, 0) == QColor(
        *dim_color(done_color((247, 245, 240)))
    )

    view.set_active_color(None)

    assert view._image.pixelColor(2, 0) == QColor(179, 38, 46)
    assert view._image.pixelColor(1, 0) == QColor(*done_color((247, 245, 240)))
