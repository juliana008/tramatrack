import time

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QKeyEvent, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.domain.grid import Grid
from tramatrack.domain.project import DesignerCredit
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_view import (
    DARK_INK,
    FABRIC,
    LIGHT_INK,
    MARGIN,
    ChartView,
    ViewMode,
    chart_image,
    edge_numbers,
    hover_text,
    ink_for,
    is_heavy_line,
)
from tramatrack.ui.screens import ProjectPage

COLORS = (
    ChartColor("Tecido", (240, 240, 240), "", fabric=True),
    ChartColor("Branco", (247, 245, 240), "★"),
    ChartColor("Vermelho", (179, 38, 46), "♥"),
)


def _chart(cols: int = 40, rows: int = 30) -> StitchChart:
    cells = tuple(
        tuple((row * cols + col) % len(COLORS) for col in range(cols))
        for row in range(rows)
    )
    grid = Grid(cols, rows, (0, 0), (cols, 0), (cols, rows), (0, rows))
    return StitchChart(grid, COLORS, cells)


def _view(
    chart: StitchChart | None = None, size: tuple[int, int] = (600, 400)
) -> ChartView:
    view = ChartView()
    view.resize(*size)
    view.show()
    view.set_chart(chart or _chart())
    return view


def _wheel(
    view: ChartView,
    modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier,
    angle: tuple[int, int] = (0, -120),
    pixels: tuple[int, int] = (0, 0),
    at: QPointF | None = None,
) -> None:
    point = at or QPointF(view.viewport().rect().center())
    event = QWheelEvent(
        point,
        view.viewport().mapToGlobal(point),
        QPoint(*pixels),
        QPoint(*angle),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    view.wheelEvent(event)


def test_edge_numbers_are_one_and_every_tenth() -> None:
    assert edge_numbers(35) == [1, 10, 20, 30]
    assert edge_numbers(40) == [1, 10, 20, 30, 40]
    assert edge_numbers(5) == [1]
    assert edge_numbers(0) == []


def test_every_tenth_line_and_the_border_are_heavy() -> None:
    assert [i for i in range(0, 26) if is_heavy_line(i, 25)] == [0, 10, 20, 25]
    assert not is_heavy_line(5, 25)


def test_arrows_mark_the_center_on_the_four_sides(qapp: QApplication) -> None:
    view = _view(_chart(40, 30), (400, 300))
    QApplication.processEvents()
    image = view.viewport().grab().toImage()
    cx, cy = image.width() // 2, image.height() // 2
    arrow = QColor("#8C8172")

    def has_arrow(points: list[tuple[int, int]]) -> bool:
        return any(image.pixelColor(x, y) == arrow for x, y in points)

    column = [(cx, y) for y in range(0, image.height())]
    row = [(x, cy) for x in range(0, image.width())]
    assert has_arrow(column)
    assert has_arrow(row)


def test_hover_text_names_the_cell() -> None:
    chart = _chart()

    assert hover_text(chart, None) == "Passe o mouse sobre o gráfico"
    assert hover_text(None, (0, 0)) == "Passe o mouse sobre o gráfico"
    assert hover_text(chart, (0, 0)) == "Linha 1 · Coluna 1 · tecido (bloqueado)"
    assert hover_text(chart, (0, 2)) == "Linha 1 · Coluna 3 · ♥ Vermelho"


def test_ink_contrasts_with_the_cell() -> None:
    assert ink_for((247, 245, 240)) == DARK_INK
    assert ink_for((47, 107, 69)) == LIGHT_INK


def test_chart_image_has_one_pixel_per_cell_and_fabric_color(
    qapp: QApplication,
) -> None:
    image = chart_image(_chart(cols=7, rows=3))

    assert (image.width(), image.height()) == (7, 3)
    assert image.pixelColor(0, 0) == QColor(FABRIC)
    assert image.pixelColor(2, 0) == QColor(179, 38, 46)


def test_starts_with_the_whole_chart_in_sight(qapp: QApplication) -> None:
    view = _view()

    assert view.fitted
    first = view.cell_rect(0, 0)
    last = view.cell_rect(29, 39)
    viewport = view.viewport().rect()
    assert first.left() >= MARGIN - 1 and first.top() >= MARGIN - 1
    assert last.right() <= viewport.width() - MARGIN + 1
    assert last.bottom() <= viewport.height() - MARGIN + 1


@pytest.mark.parametrize(
    "modifiers",
    [Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier],
)
def test_wheel_zooms_around_the_pointer(
    qapp: QApplication, modifiers: Qt.KeyboardModifier
) -> None:
    view = _view()
    before = view.cell_size
    pointer = view.cell_rect(10, 20).center()

    _wheel(view, modifiers, (0, 240), at=pointer)

    assert view.cell_size > before
    assert not view.fitted
    assert view.cell_at(pointer) == (10, 20)


def test_shift_wheel_and_trackpad_scroll(qapp: QApplication) -> None:
    view = _view()
    view.zoom_by(4)
    vbar, hbar = view.verticalScrollBar(), view.horizontalScrollBar()
    vbar.setValue(0)
    hbar.setValue(0)

    before = view.cell_size
    _wheel(view, Qt.KeyboardModifier.ShiftModifier)
    assert hbar.value() > 0
    assert view.cell_size == before

    v, h = vbar.value(), hbar.value()
    _wheel(view, angle=(-30, -30), pixels=(-25, -15))
    assert (hbar.value(), vbar.value()) == (h + 25, v + 15)


def test_keys_zoom_and_scroll(qapp: QApplication) -> None:
    view = _view()
    before = view.cell_size

    QTest.keyClick(view, Qt.Key.Key_Plus)
    assert view.cell_size > before
    QTest.keyClick(view, Qt.Key.Key_Minus)
    assert view.cell_size == pytest.approx(before)

    view.zoom_by(4)
    view.verticalScrollBar().setValue(0)
    for _ in range(31):
        QTest.keyClick(view, Qt.Key.Key_Down)
    assert view.verticalScrollBar().value() > 0


def test_zoom_has_limits(qapp: QApplication) -> None:
    view = _view()
    fit = view.cell_size

    for _ in range(50):
        view.zoom_out()
    assert view.cell_size == pytest.approx(fit / 2)
    for _ in range(50):
        view.zoom_in()
    assert view.cell_size == pytest.approx(80)


@pytest.mark.parametrize(
    "button", [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton]
)
def test_right_and_middle_buttons_drag_the_chart(
    qapp: QApplication, button: Qt.MouseButton
) -> None:
    view = _view()
    view.zoom_by(4)
    hbar = view.horizontalScrollBar()
    hbar.setValue(100)
    viewport = view.viewport()

    assert view.progress is not None

    QTest.mousePress(viewport, button, pos=QPoint(300, 200))
    QTest.mouseMove(viewport, QPoint(260, 200))
    QTest.mouseRelease(viewport, button, pos=QPoint(260, 200))

    assert hbar.value() == 140
    assert not view.progress.done_cells()
    QTest.mouseMove(viewport, QPoint(200, 200))
    assert hbar.value() == 140


def test_hover_reports_the_cell_and_leaving(qapp: QApplication) -> None:
    view = _view()
    seen: list[object] = []
    view.hovered.connect(seen.append)

    QTest.mouseMove(view.viewport(), view.cell_rect(4, 7).center().toPoint())
    QTest.mouseMove(view.viewport(), QPoint(2, 2))

    assert seen == [(4, 7), None]


def test_numbers_stay_on_the_edges_when_scrolled(qapp: QApplication) -> None:
    view = _view()
    view.zoom_by(6)
    view.horizontalScrollBar().setValue(view.horizontalScrollBar().maximum())
    view.verticalScrollBar().setValue(view.verticalScrollBar().maximum())
    QApplication.processEvents()

    image = view.viewport().grab().toImage()

    # The bands behind the numbers cover the scrolled chart on both edges.
    band = QColor("#F6F1E9")
    assert image.pixelColor(image.width() // 2, 4).red() >= band.red() - 10
    assert image.pixelColor(4, image.height() // 2).red() >= band.red() - 10


def test_paints_a_300_by_300_chart_quickly(qapp: QApplication) -> None:
    view = _view(_chart(300, 300), (1000, 700))
    for factor in (1, 8, 3):
        view.zoom_by(factor)
        start = time.perf_counter()
        view.viewport().grab()
        assert time.perf_counter() - start < 0.5


def test_project_page_shows_the_chart_and_the_hovered_cell(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.resize(1366, 768)
    page.show()
    page.show_project("Enfeite", DesignerCredit())
    page.show_chart(_chart())
    QApplication.processEvents()
    view = page.chart_view

    QTest.mouseMove(view.viewport(), view.cell_rect(0, 2).center().toPoint())
    assert page.hover_label.text() == "Linha 1 · Coluna 3 · ♥ Vermelho"

    view.zoom_by(3)
    page.keyPressEvent(
        QKeyEvent(
            QKeyEvent.Type.KeyPress, Qt.Key.Key_0, Qt.KeyboardModifier.NoModifier, "0"
        )
    )
    assert view.fitted

    view.zoom_by(3)
    page.fit_button.click()
    assert view.fitted


def test_view_modes_change_the_cell_colors() -> None:
    chart = _chart()
    original = chart_image(chart, ViewMode.ORIGINAL)
    symbols = chart_image(chart, ViewMode.SYMBOLS)
    assert original == chart_image(chart)
    assert QColor(original.pixel(2, 0)).name() == "#b3262e"
    assert {symbols.pixelColor(c, 0).name() for c in range(3)} == {"#ffffff"}


def test_view_mode_is_kept_and_default_is_color_with_symbol(
    qapp: QApplication,
) -> None:
    view = _view()
    assert view.view_mode is ViewMode.COLOR_SYMBOLS
    view.zoom_by(3)
    cell = view.cell_size
    for mode in ViewMode:
        view.set_view_mode(mode)
        assert view.view_mode is mode
        assert view.cell_size == cell
        view.viewport().grab()


def test_segmented_control_switches_the_mode(qapp: QApplication) -> None:
    page = ProjectPage()
    page.show_chart(_chart())
    assert page.mode_buttons[ViewMode.COLOR_SYMBOLS].isChecked()
    page.mode_buttons[ViewMode.SYMBOLS].click()
    assert page.chart_view.view_mode is ViewMode.SYMBOLS
    assert not page.mode_buttons[ViewMode.COLOR_SYMBOLS].isChecked()
    page.mode_buttons[ViewMode.ORIGINAL].click()
    assert page.chart_view.view_mode is ViewMode.ORIGINAL
