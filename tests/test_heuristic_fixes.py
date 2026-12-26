"""Defects found by the heuristic evaluation (RNF11)."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QScrollArea

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.domain.grid import Grid
from tramatrack.ui.help_page import FIRST_STEPS
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import DropArea
from tramatrack.ui.threads_page import ThreadsPage


@pytest.fixture
def window(qapp: QApplication) -> Iterator[MainWindow]:
    window = MainWindow()
    window.resize(1366, 768)
    window.show()
    yield window
    window.close()
    window.deleteLater()


def _drag(area: DropArea, urls: list[QUrl]) -> tuple[bool, list[Path]]:
    """Drag and drop URLs on the area: whether accepted, and what it told."""
    data = QMimeData()
    data.setUrls(urls)
    told: list[Path] = []
    area.file_dropped.connect(told.append)
    buttons = Qt.MouseButton.LeftButton
    modifiers = Qt.KeyboardModifier.NoModifier
    enter = QDragEnterEvent(
        QPoint(5, 5), Qt.DropAction.CopyAction, data, buttons, modifiers
    )
    enter.ignore()
    area.dragEnterEvent(enter)
    drop = QDropEvent(QPoint(5, 5), Qt.DropAction.CopyAction, data, buttons, modifiers)
    area.dropEvent(drop)
    area.file_dropped.disconnect(told.append)
    return enter.isAccepted(), told


def test_one_file_can_be_dropped_on_the_empty_state(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = tmp_path / "flor.png"
    chart.write_bytes(b"x")
    area = DropArea()
    url = QUrl.fromLocalFile(str(chart))

    assert area.acceptDrops()
    assert _drag(area, [url]) == (True, [chart])
    assert _drag(area, [url, url]) == (False, [])
    assert _drag(area, [QUrl.fromLocalFile(str(tmp_path))]) == (False, [])
    assert _drag(area, [QUrl("https://example.com/flor.png")]) == (False, [])


def test_the_step_of_a_file_error_is_arquivo(window: MainWindow) -> None:
    wizard = window.import_wizard

    wizard.show_file_error("Erro", "a.txt", "Porque sim.", "tente outro.")

    current = [label.property("current") for label in wizard.step_labels]
    assert current == [True, False, False, False]
    assert [label.text() for label in wizard.step_labels] == [
        "! Arquivo",
        "2 Grid",
        "3 Cores",
        "4 Projeto",
    ]


def test_coming_back_to_the_last_step_keeps_the_name(window: MainWindow) -> None:
    window.imported_path = Path("flor.png")
    wizard = window.import_wizard
    window._show_details()
    wizard.name_edit.setText("Toalha da vó")

    window._show_details()

    assert wizard.project_name == "Toalha da vó"


def test_the_grid_step_fits_after_the_longer_steps(
    qapp: QApplication, window: MainWindow
) -> None:
    wizard = window.import_wizard
    pixels = np.full((600, 800, 3), 255, np.uint8)
    grid = Grid(40, 30, (0, 0), (800, 0), (800, 600), (0, 600))
    window.show_screen(window.current_screen.IMPORT)
    wizard.show_grid_preview(ChartImage(pixels, ChartKind.IMAGE), grid)
    colors = ColorList.of(
        ChartColors(((200, 10, 10), (10, 10, 200)), ((0, 0, 0, 1, 1),))
    )
    wizard.show_colors(colors, Sensitivity())
    scroll = wizard.findChild(QScrollArea, "importScroll")
    assert scroll is not None
    for button in (wizard.next_button, wizard.next_button):
        button.click()
        qapp.processEvents()

    wizard.back_button.click()
    wizard.back_button.click()
    qapp.processEvents()

    assert wizard.step == 0
    assert scroll.verticalScrollBar().maximum() == 0


def test_the_empty_catalog_texts_wrap(qapp: QApplication) -> None:
    page = ThreadsPage()
    page.resize(360, 600)
    page.show()
    qapp.processEvents()

    for label in page.nothing.findChildren(type(page.heading)):
        assert label.wordWrap()
    page.close()


def test_the_help_puts_the_doubts_in_the_colors_step() -> None:
    grid_step, colors_step = FIRST_STEPS[1], FIRST_STEPS[2]

    assert "conferir" not in grid_step
    assert "pontos a conferir" in colors_step
