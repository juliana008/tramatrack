from pathlib import Path

import numpy as np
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

    dialog.view.set_corner(0, (-20.0, 90.0))

    assert dialog.view.corners[0] == (0.0, 40.0)


def test_bad_corners_show_a_message_and_keep_the_dialog_open(
    qapp: QApplication,
) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.view.set_corner(0, (45.0, 35.0))
    dialog.apply_button.click()

    assert dialog.result_grid is None
    assert dialog.error_label.text()


def test_cancel_gives_no_grid(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.cancel_button.click()

    assert dialog.result_grid is None


def test_zoom_buttons_change_the_zoom(qapp: QApplication) -> None:
    dialog = GridCalibrationDialog(CHART, START)

    dialog.zoom_in_button.click()
    assert dialog.view.zoom > 1
    dialog.zoom_out_button.click()
    dialog.zoom_out_button.click()
    assert dialog.view.zoom < 1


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
