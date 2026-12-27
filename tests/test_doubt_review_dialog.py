import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import CellDoubt, ChartColors
from tramatrack.domain.grid import Grid
from tramatrack.ui.doubt_review_dialog import DoubtReviewDialog, point_label
from tramatrack.ui.style import style_sheet

WHITE = (255, 255, 255)
RED = (200, 30, 40)
GREEN = (30, 120, 60)
CHART = ChartImage(np.full((40, 60, 3), 255, dtype=np.uint8), ChartKind.IMAGE)
GRID = Grid(3, 2, (0.0, 0.0), (60.0, 0.0), (60.0, 40.0), (0.0, 40.0))
FOUND = ChartColors(
    (WHITE, RED, GREEN),
    ((0, 1, 2), (0, 0, 1)),
    (CellDoubt(0, 1, 0), CellDoubt(1, 2, 2)),
)


def _dialog(colors: ColorList) -> tuple[DoubtReviewDialog, list[ColorList]]:
    """Open the dialog wired the way the main window wires it."""
    dialog = DoubtReviewDialog(CHART, GRID, colors)
    lists = [colors]

    def confirm(row: int, col: int, index: int) -> None:
        lists.append(lists[-1].choose(row, col, index))
        dialog.show_colors(lists[-1])

    dialog.cell_confirmed.connect(confirm)
    return dialog, lists


def test_starts_on_the_first_cell_with_the_suggestion(qapp: QApplication) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND).rename(1, "Vermelho"))

    assert dialog.current == 0
    assert dialog.progress.text() == "0 de 2 conferidos"
    assert dialog.points.count() == 2
    assert dialog.points.item(0).text() == "L1 · C2"
    assert dialog.where.text() == "Linha 1, coluna 2"
    assert "Vermelho" in dialog.test_text.text()
    assert "(sugestão do app)" in dialog.test_text.text()
    assert dialog.reset_button.isHidden()
    assert dialog.swatches[1].isChecked()


def test_trying_another_color_and_going_back_to_the_suggestion(
    qapp: QApplication,
) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND))

    dialog.swatches[0].click()
    assert dialog.tested() == 0
    assert "sugestão" not in dialog.test_text.text()
    assert not dialog.reset_button.isHidden()

    dialog.reset_button.click()
    assert dialog.tested() == 1


def test_confirming_sets_the_cell_and_goes_to_the_next(qapp: QApplication) -> None:
    dialog, lists = _dialog(ColorList.of(FOUND))

    dialog.swatches[0].click()
    dialog.confirm_button.click()

    assert lists[-1].chart_colors.cells[0][1] == 0
    assert dialog.current == 1
    assert dialog.progress.text() == "1 de 2 conferidos"
    assert dialog.points.item(0).text() == "✓ L1 · C2"
    assert dialog.where.text() == "Linha 2, coluna 3"


def test_after_the_last_cell_all_are_checked_and_can_be_seen_again(
    qapp: QApplication,
) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND))

    dialog.confirm_button.click()
    dialog.confirm_button.click()

    assert dialog.current == -1
    assert dialog.card.isHidden()
    assert not dialog.done_box.isHidden()

    dialog.restart_button.click()
    assert dialog.current == 0
    assert dialog.where.text() == "Linha 1, coluna 2 · conferido"


def test_picking_a_point_button_or_the_cell_on_the_chart(qapp: QApplication) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND))
    dialog.resize(900, 600)
    dialog.show()
    QApplication.processEvents()

    dialog.points.setCurrentRow(1)
    assert dialog.current == 1

    view = dialog.preview
    center = view.mapFromScene(*GRID.cell_center(0, 1))
    # The right button only drags the chart.
    QTest.mouseClick(view.viewport(), Qt.MouseButton.RightButton, pos=QPoint(center))
    assert dialog.current == 1
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(center))
    assert dialog.current == 0
    dialog.close()


def test_the_fabric_is_offered_as_tecido(qapp: QApplication) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND).set_fabric(0, True))

    assert dialog.swatches[0].accessibleName() == "Testar Tecido"


def test_point_label_marks_checked_cells() -> None:
    cell = ColorList.of(FOUND).choose(0, 1, 1).doubtful_cells[0]

    assert point_label(cell) == "✓ L1 · C2"


def test_the_chart_can_be_zoomed_with_buttons(qapp: QApplication) -> None:
    dialog, _ = _dialog(ColorList.of(FOUND))
    start = dialog.preview.zoom

    dialog.zoom_buttons.zoom_in_button.click()
    assert dialog.preview.zoom > start
    assert not dialog.preview.fitted
    dialog.zoom_buttons.fit_button.click()
    assert dialog.preview.fitted


def test_accept_all_confirms_every_cell_with_one_click(qapp: QApplication) -> None:
    dialog = DoubtReviewDialog(CHART, GRID, ColorList.of(FOUND))
    lists = [ColorList.of(FOUND)]

    def accept() -> None:
        lists.append(lists[-1].accept_doubts())
        dialog.show_colors(lists[-1])

    dialog.all_accepted.connect(accept)
    dialog.swatches[0].click()  # a test of another color is dropped
    dialog.accept_all_button.click()

    assert all(cell.checked for cell in lists[-1].doubtful_cells)
    assert dialog.current == -1
    assert not dialog.done_box.isHidden()
    assert dialog.accept_all_button.isHidden()
    assert dialog.progress.text() == "2 de 2 conferidos"


@pytest.mark.parametrize("symbols", [True, False])
def test_the_samples_show_symbols_only_when_wanted(
    qapp: QApplication, symbols: bool
) -> None:
    colors = ColorList.of(FOUND)
    dialog = DoubtReviewDialog(CHART, GRID, colors, symbols=symbols)

    for button, group in zip(dialog.swatches, colors.groups, strict=True):
        wanted = group.symbol if symbols and not group.fabric else ""
        assert button.text() == wanted
    tested = colors.groups[dialog.tested()]
    assert dialog.test_swatch.text() == (tested.symbol if symbols else "")


@pytest.mark.parametrize("scale", [1.0, 1.3, 1.5])
def test_the_title_is_not_cut_with_large_text(qapp: QApplication, scale: float) -> None:
    before = qapp.styleSheet()
    qapp.setStyleSheet(style_sheet(scale))
    try:
        dialog, _ = _dialog(ColorList.of(FOUND))
        dialog.resize(1180, 600)
        dialog.show()
        qapp.processEvents()

        title = dialog.title
        assert title.width() >= title.fontMetrics().horizontalAdvance(title.text())
        assert title.height() >= title.fontMetrics().height()
    finally:
        qapp.setStyleSheet(before)
