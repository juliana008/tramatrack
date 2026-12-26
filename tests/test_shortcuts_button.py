"""The "?" button that lists the shortcuts of a screen (#176)."""

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFrame, QLabel, QWidget

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.domain.grid import Grid
from tramatrack.ui.grid_calibration_dialog import GridCalibrationDialog
from tramatrack.ui.screens import ProjectPage


def _texts(widget: QWidget) -> list[str]:
    return [label.text() for label in widget.findChildren(QLabel)]


def test_the_embroider_screen_lists_the_shortcuts_only_on_demand(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.show()
    button = page.shortcuts_button

    assert not button.popup.isVisible()
    footer = page.findChild(QFrame, "projectFooter")
    assert footer is not None
    assert not any("Shift + arrastar" in text for text in _texts(footer))

    button.click()

    assert button.popup.isVisible()
    assert "Arrastar com o botão direito, ou setas" in _texts(button.popup)
    assert "Rodinha do mouse, + ou −" in _texts(button.popup)
    QTest.keyClick(button.popup, Qt.Key.Key_Escape)
    assert not button.popup.isVisible()
    page.close()


def test_the_grid_adjustment_moves_its_shortcuts_to_the_button(
    qapp: QApplication,
) -> None:
    chart = ChartImage(np.zeros((40, 50, 3), dtype=np.uint8), ChartKind.IMAGE)
    grid = Grid(4, 3, (5.0, 5.0), (45.0, 5.0), (45.0, 35.0), (5.0, 35.0))
    dialog = GridCalibrationDialog(chart, grid)
    dialog.show()

    shown = _texts(dialog)
    assert not any("botão direito" in text for text in _texts_outside_popup(dialog))
    assert any(text.startswith("Arraste um canto") for text in shown)
    assert not dialog.shortcuts_button.autoDefault()

    dialog.shortcuts_button.click()

    popup = dialog.shortcuts_button.popup
    assert popup.isVisible()
    assert "Shift + setas" in _texts(popup)
    QTest.keyClick(popup, Qt.Key.Key_Escape)
    assert not popup.isVisible()
    assert dialog.isVisible()
    dialog.close()


def _texts_outside_popup(dialog: GridCalibrationDialog) -> list[str]:
    inside = set(dialog.shortcuts_button.popup.findChildren(QLabel))
    return [x.text() for x in dialog.findChildren(QLabel) if x not in inside]
