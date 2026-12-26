from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_view import (
    DONE_SYMBOLS_CELL,
    FABRICS,
    ChartView,
    ViewMode,
    area_label,
    chart_image,
    dim_color,
    done_color,
)
from tramatrack.ui.screens import ProjectPage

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
    assert done_color((0, 0, 0)) == (88, 87, 85)


def test_chart_image_washes_out_done_stitches(qapp: QApplication) -> None:
    chart = _chart()
    progress = StitchProgress(chart)
    progress.set_done(0, 2, True)

    image = chart_image(chart, ViewMode.COLOR_SYMBOLS, progress)

    assert image.pixelColor(2, 0) == QColor(*done_color((179, 38, 46)))
    assert image.pixelColor(5, 0) == QColor(*(179, 38, 46))
    symbols = chart_image(chart, ViewMode.SYMBOLS, progress)
    assert symbols.pixelColor(2, 0) == QColor(*DONE_SYMBOLS_CELL)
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
    background = QColor(*DONE_SYMBOLS_CELL)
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
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 2))
    assert view.progress is not None and view.progress.is_done(0, 2)
    assert view._image.pixelColor(2, 0) == QColor(*done_color((179, 38, 46)))

    view.set_active_color(None)

    assert view._image.pixelColor(2, 0) == QColor(*done_color((179, 38, 46)))
    assert view._image.pixelColor(1, 0) == QColor(247, 245, 240)


def test_progress_only_changes_stitches_of_the_given_color() -> None:
    progress = StitchProgress(_chart())

    assert progress.toggle(0, 1, color=2) is None
    assert progress.set_done(0, 1, True, color=2) is False
    assert not progress.can_undo
    assert progress.toggle(0, 2, color=2) is True
    assert progress.toggle(0, 2, color=1) is None
    assert progress.done_cells() == {(0, 2)}


def test_click_and_keyboard_leave_other_colors_alone(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    progress.set_done(0, 4, True)
    view.set_active_color(2)
    emitted: list[int] = []
    view.marked.connect(lambda: emitted.append(1))

    for col in (1, 4):
        QTest.mouseClick(
            view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, col)
        )
        QTest.keyClick(view, Qt.Key.Key_Space)

    assert progress.done_cells() == {(0, 4)}
    assert emitted == []


def test_drag_marks_and_unmarks_only_the_active_color(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    progress.set_done(0, 4, True)
    view.set_active_color(2)
    viewport = view.viewport()

    def drag(start: int, end: int) -> None:
        QTest.mousePress(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, start))
        QTest.mouseMove(viewport, _at(view, 0, end))
        QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, pos=_at(view, 0, end))

    drag(2, 8)
    assert progress.done_cells() == {(0, 2), (0, 4), (0, 5), (0, 8)}
    drag(1, 8)
    assert progress.done_cells() == {(0, 2), (0, 4), (0, 5), (0, 8)}
    drag(8, 1)
    assert progress.done_cells() == {(0, 4)}


SHIFT = Qt.KeyboardModifier.ShiftModifier
CTRL_SHIFT = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier


def _drag_area(
    view: ChartView,
    start: tuple[int, int],
    end: tuple[int, int],
    modifier: Qt.KeyboardModifier = SHIFT,
    release: bool = True,
) -> None:
    viewport = view.viewport()
    QTest.mousePress(
        viewport, Qt.MouseButton.LeftButton, modifier, pos=_at(view, *start)
    )
    QTest.mouseMove(viewport, _at(view, *end))
    if release:
        QTest.mouseRelease(
            viewport, Qt.MouseButton.LeftButton, modifier, pos=_at(view, *end)
        )


def test_area_marks_only_stitches_of_every_color_without_an_active_one() -> None:
    progress = StitchProgress(_chart())

    changed = progress.set_area((0, 0), (1, 3), True)

    expected = {(r, c) for r in range(2) for c in range(4) if progress.can_mark(r, c)}
    assert set(changed) == expected
    assert progress.done_cells() == expected
    assert progress.area_changes((0, 0), (1, 3), True) == []
    assert len(progress.area_changes((0, 0), (1, 3), False)) == len(expected)


def test_area_only_changes_the_active_color_and_clips_to_the_chart() -> None:
    progress = StitchProgress(_chart())

    changed = progress.set_area((-3, -3), (99, 99), True, color=2)

    assert changed
    assert all(_chart().cells[r][c] == 2 for r, c in changed)
    assert progress.count_of_color(2).done == progress.count_of_color(2).total
    assert progress.count_of_color(1).done == 0


def test_shift_drag_marks_the_area_on_release_and_emits_once(
    qapp: QApplication,
) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    emitted: list[int] = []
    view.marked.connect(lambda: emitted.append(1))

    _drag_area(view, (0, 1), (1, 4), release=False)

    assert view.selecting_area
    assert progress.done_count == 0
    QTest.mouseRelease(
        view.viewport(), Qt.MouseButton.LeftButton, SHIFT, pos=_at(view, 1, 4)
    )
    assert not view.selecting_area
    assert progress.done_cells() == {
        (r, c) for r in range(2) for c in range(1, 5) if progress.can_mark(r, c)
    }
    assert emitted == [1]


def test_ctrl_shift_drag_unmarks_the_area(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    progress.set_area((0, 0), (5, 11), True)
    total = progress.done_count

    _drag_area(view, (0, 0), (0, 11), CTRL_SHIFT)

    assert progress.done_count == total - len(
        [c for c in range(12) if progress.can_mark(0, c)]
    )
    assert not any(progress.is_done(0, c) for c in range(12))


def test_area_with_an_active_color_marks_only_that_color(qapp: QApplication) -> None:
    view = _view()
    view.set_active_color(2)

    _drag_area(view, (0, 0), (5, 11))

    progress = view.progress
    assert progress is not None
    assert progress.count_of_color(2).done == progress.count_of_color(2).total
    assert progress.count_of_color(1).done == 0


def test_area_may_start_and_end_outside_the_chart(qapp: QApplication) -> None:
    view = _view()
    viewport = view.viewport()
    start = _at(view, 0, 0) - QPoint(20, 20)
    end = _at(view, 1, 3)

    QTest.mousePress(viewport, Qt.MouseButton.LeftButton, SHIFT, pos=start)
    QTest.mouseMove(viewport, end)
    QTest.mouseRelease(viewport, Qt.MouseButton.LeftButton, SHIFT, pos=end)

    assert view.progress is not None and view.progress.done_count > 0


def test_escape_cancels_only_the_area(qapp: QApplication) -> None:
    view = _view()
    emitted: list[int] = []
    view.marked.connect(lambda: emitted.append(1))

    _drag_area(view, (0, 0), (5, 11), release=False)
    QTest.keyClick(view, Qt.Key.Key_Escape)
    QTest.mouseRelease(
        view.viewport(), Qt.MouseButton.LeftButton, SHIFT, pos=_at(view, 5, 11)
    )

    assert not view.selecting_area
    assert view.progress is not None and view.progress.done_count == 0
    assert emitted == []


def test_page_escape_cancels_the_area_before_the_active_color(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.resize(1000, 600)
    page.show()
    page.show_chart(_chart())
    page.color_cards.set_active(2)
    view = page.chart_view

    _drag_area(view, (0, 0), (2, 2), release=False)
    QTest.keyClick(page, Qt.Key.Key_Escape)

    assert not view.selecting_area
    assert view.active_color == 2
    QTest.keyClick(page, Qt.Key.Key_Escape)
    assert view.active_color is None


def test_area_label_tells_what_will_change() -> None:
    assert area_label(12, False, None) == "Marcar 12 pontos (todas as cores)"
    assert area_label(1, True, "Vermelho") == "Desmarcar 1 ponto (vermelho)"


def test_area_selection_is_painted_with_its_label(qapp: QApplication) -> None:
    view = _view()

    _drag_area(view, (1, 1), (3, 4), release=False)
    image = view.viewport().grab().toImage()

    rect = view.cell_rect(1, 1)
    y = int(rect.center().y())
    row = [
        image.pixelColor(x, y)
        for x in range(int(rect.left()) - 3, int(rect.left()) + 4)
    ]
    assert QColor("#2F6FB0") in row


def test_symbols_mode_shows_a_done_stitch_clearly_apart_from_a_pending_one() -> None:
    chart = _chart()
    done = StitchProgress(chart, [(0, 1)])
    image = chart_image(chart, ViewMode.SYMBOLS, done)
    pending, marked = image.pixelColor(2, 0), image.pixelColor(1, 0)

    assert pending == QColor("#FFFFFF")
    assert abs(pending.green() - marked.green()) >= 40


def test_fabric_is_locked_and_keeps_the_normal_pointer(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    QTest.mouseMove(view.viewport(), _at(view, 0, 0))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=_at(view, 0, 0))

    assert view.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor
    assert progress.done_count == 0


def test_a_darker_fabric_colors_only_the_fabric(qapp: QApplication) -> None:
    view = _view()
    thread = view._image.pixelColor(2, 0)

    view.set_fabric("green")

    assert view._image.pixelColor(0, 0) == QColor(FABRICS["green"][1])
    assert view._image.pixelColor(2, 0) == thread
    view.set_fabric("unknown")
    assert view.fabric == "raw"


def test_the_arrows_move_a_cell_and_space_marks_it(qapp: QApplication) -> None:
    view = _view()
    progress = view.progress
    assert progress is not None
    told: list[object] = []
    view.hovered.connect(told.append)
    assert view.cursor_cell is None

    QTest.keyClick(view, Qt.Key.Key_Right)
    first = view.cursor_cell
    assert first is not None
    QTest.keyClick(view, Qt.Key.Key_Right)
    cell = view.cursor_cell
    assert cell == (first[0], first[1] + 1)
    assert told[-1] == cell
    assert view.chart is not None
    fabric = view.chart.colors[view.chart.cells[cell[0]][cell[1]]].fabric
    if fabric:
        QTest.keyClick(view, Qt.Key.Key_Right)
        cell = view.cursor_cell
    assert cell is not None

    QTest.keyClick(view, Qt.Key.Key_Space)
    assert progress.is_done(*cell)
    QTest.keyClick(view, Qt.Key.Key_Space)
    assert not progress.is_done(*cell)
    view.undo()
    assert progress.is_done(*cell)


def test_the_cell_stops_at_the_edges(qapp: QApplication) -> None:
    view = _view()
    assert view.chart is not None
    grid = view.chart.grid

    for _ in range(grid.cols + grid.rows):
        QTest.keyClick(view, Qt.Key.Key_Left)
        QTest.keyClick(view, Qt.Key.Key_Up)
    assert view.cursor_cell == (0, 0)


def test_tab_reaches_the_chart_and_a_click_hides_the_cell(
    qapp: QApplication,
) -> None:
    view = _view()
    assert view.focusPolicy() == Qt.FocusPolicy.StrongFocus
    view.activateWindow()
    qapp.processEvents()
    view.clearFocus()
    view.setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()
    assert view.cursor_cell is not None
    progress = view.progress
    assert progress is not None
    assert not progress.done_count

    point = view.cell_rect(0, 1).center().toPoint()
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert view.cursor_cell is None
    assert progress.is_done(0, 1)
    # The first key only shows the cell again, where the click was.
    QTest.keyClick(view, Qt.Key.Key_Space)
    assert view.cursor_cell == (0, 1)
    assert progress.is_done(0, 1)


def test_the_cell_goes_to_the_next_missing_stitch(qapp: QApplication) -> None:
    view = _view()
    found = view.go_to_next_missing()
    assert found is not None
    assert view.cursor_cell is None

    QTest.keyClick(view, Qt.Key.Key_Space)

    assert view.cursor_cell == found
