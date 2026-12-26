from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from synthetic.files import save_image
from synthetic.generator import ChartSpec, generate
from tramatrack.application.chart_import import ChartImage, ChartKind, ImportChart
from tramatrack.domain.grid import Grid
from tramatrack.infrastructure.image_reader import ImageChartReader
from tramatrack.ui.grid_calibration_dialog import GridCalibrationDialog
from tramatrack.ui.main_window import MainWindow

CHART = ChartImage(np.zeros((40, 50, 3), dtype=np.uint8), ChartKind.IMAGE)
START = Grid(4, 3, (5.0, 5.0), (45.0, 5.0), (45.0, 35.0), (5.0, 35.0))


def test_apply_returns_moved_corners_and_counts(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.view.set_corner(2, (40.0, 30.0))
    dialog.cols_box.setValue(8)
    dialog.rows_box.setValue(6)
    dialog.apply_button.click()

    grid = dialog.result_grid
    assert grid is not None
    assert (grid.cols, grid.rows) == (8, 6)
    assert grid.bottom_right == (40.0, 30.0)


def test_corners_stay_inside_the_image(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.view.set_corner(0, (-20.0, -9.0))

    assert dialog.view.corners[0] == (0.0, 0.0)


def test_dragging_a_corner_keeps_a_rectangle(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.view.set_corner(1, (40.0, 10.0))

    assert dialog.view.corners == ((5.0, 10.0), (40.0, 10.0), (40.0, 35.0), (5.0, 35.0))


def test_a_tilted_grid_keeps_its_tilt_and_right_angles(qapp: QApplication) -> None:
    tilted = Grid(4, 3, (10.0, 5.0), (40.0, 8.0), (37.0, 38.0), (7.0, 35.0))
    dialog = GridCalibrationDialog(CHART, tilted)

    dialog.view.set_corner(2, (39.0, 36.0))

    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = dialog.view.corners
    top = (x1 - x0, y1 - y0)
    side = (x3 - x0, y3 - y0)
    assert abs(top[0] * side[0] + top[1] * side[1]) < 1e-6
    assert abs(top[1] / top[0] - 0.1) < 1e-6
    assert dialog.view.corners[0] == (10.0, 5.0)


def test_a_corner_cannot_cross_the_opposite_one(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.view.set_corner(0, (49.0, 39.0))
    dialog.apply_button.click()

    assert dialog.result_grid is not None
    x, y = dialog.view.corners[0]
    assert x < 45.0 and y < 35.0


def test_cancel_gives_no_grid(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.cancel_button.click()

    assert dialog.result_grid is None


def test_zoom_buttons_change_the_zoom(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    start = dialog.view.zoom
    dialog.zoom_in_button.click()
    zoomed = dialog.view.zoom
    assert zoomed > start
    dialog.zoom_out_button.click()
    assert dialog.view.zoom < zoomed


def test_the_wizard_button_runs_the_calibration_and_keeps_the_grid(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    seen: list[Grid] = []
    answer = Grid(7, 5, (1.0, 1.0), (30.0, 1.0), (30.0, 20.0), (1.0, 20.0))

    def calibrate(image: ChartImage, first: Grid) -> Grid | None:
        seen.append(first)
        return answer

    window = MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        calibrate=calibrate,
    )
    window.projects_page.choose_file_button.click()

    window.import_wizard.calibrate_button.click()

    assert window.grid == answer
    assert seen[0].cols == 10
    window.import_wizard.calibrate_button.click()
    assert seen[1] == answer


def _shown_dialog(qapp: QApplication) -> GridCalibrationDialog:
    dialog = GridCalibrationDialog(CHART, START)
    dialog.show()
    dialog.activateWindow()
    dialog.view.setFocus(Qt.FocusReason.OtherFocusReason)
    qapp.processEvents()
    return dialog


def test_tab_goes_through_the_corners_and_leaves(qapp: QApplication) -> None:
    dialog = _shown_dialog(qapp)
    view = dialog.view
    assert view.chosen_corner is None

    for corner in range(4):
        QTest.keyClick(view, Qt.Key.Key_Tab)
        assert view.chosen_corner == corner
        assert view.hasFocus()
    assert view.accessibleDescription() == "Canto inferior esquerdo"

    QTest.keyClick(view, Qt.Key.Key_Tab)
    assert not view.hasFocus()
    assert view.chosen_corner is None

    QTest.keyClick(dialog.focusWidget(), Qt.Key.Key_Backtab)
    assert view.hasFocus()
    assert view.chosen_corner == 3
    dialog.close()


def test_the_arrows_move_the_chosen_corner(qapp: QApplication) -> None:
    dialog = _shown_dialog(qapp)
    view = dialog.view
    QTest.keyClick(view, Qt.Key.Key_Tab)
    pixel = 1 / view.zoom

    QTest.keyClick(view, Qt.Key.Key_Right)
    assert view.corners[0] == pytest.approx((5.0 + pixel, 5.0))
    QTest.keyClick(view, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    assert view.corners[0] == pytest.approx((5.0 + pixel, 5.0 + 10 * pixel))
    assert view.corners[2] == pytest.approx((45.0, 35.0))
    dialog.close()
