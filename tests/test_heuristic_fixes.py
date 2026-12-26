"""Defects and proposals of the heuristic evaluation (RNF11)."""

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QApplication,
    QMessageBox,
    QScrollArea,
    QWidget,
)

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.domain.grid import Grid
from tramatrack.domain.project import DesignerCredit
from tramatrack.domain.stash import Stock
from tramatrack.domain.threads import Thread
from tramatrack.ui.credit_dialog import CreditDialog
from tramatrack.ui.folder_name_dialog import FolderNameDialog
from tramatrack.ui.help_page import FIRST_STEPS, HelpPage
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import DropArea, ImportWizard
from tramatrack.ui.threads_page import ThreadsPage
from tramatrack.ui.welcome_dialog import WelcomeDialog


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


class _FailingCreator:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def run(self, *_: object) -> None:
        raise self.error


@pytest.mark.parametrize(
    "error", [OSError("disk full"), sqlite3.OperationalError("database is locked")]
)
def test_a_project_that_cannot_be_saved_is_told_and_the_import_stays(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    told: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda _parent, title, _text: told.append(title)
    )
    window._project_creator = _FailingCreator(error)  # type: ignore[assignment]
    window._read_grid = Grid(2, 1, (0, 0), (2, 0), (2, 1), (0, 1))
    window.color_list = ColorList.of(ChartColors(((200, 10, 10),), ((0, 0),)))
    window.show_screen(window.current_screen.IMPORT)
    wizard = window.import_wizard
    wizard.name_edit.setText("Toalha")

    wizard.finished.emit()

    assert told == ["Não foi possível salvar o projeto"]
    assert window.current_screen is window.current_screen.IMPORT
    assert wizard.project_name == "Toalha"


@pytest.mark.parametrize(("leave", "left"), [(True, 1), (False, 0)])
def test_back_on_the_grid_step_asks_like_cancel(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, leave: bool, left: int
) -> None:
    asked: list[bool] = []

    def answer(_: ImportWizard) -> bool:
        asked.append(True)
        return leave

    monkeypatch.setattr(ImportWizard, "confirm_cancel", answer)
    wizard = ImportWizard()
    closed: list[bool] = []
    wizard.closed.connect(lambda: closed.append(True))

    wizard.back_button.click()

    assert asked == [True]
    assert len(closed) == left


def test_cancel_after_a_file_error_does_not_ask(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_: ImportWizard) -> bool:
        raise AssertionError("nothing to lose")

    monkeypatch.setattr(ImportWizard, "confirm_cancel", fail)
    wizard = ImportWizard()
    closed: list[bool] = []
    wizard.closed.connect(lambda: closed.append(True))
    wizard.show_file_error("Erro", "a.txt", "Porque sim.", "tente outro.")

    wizard.cancel_button.click()

    assert closed == [True]


def test_the_wait_cursor_shows_while_the_file_is_opened(window: MainWindow) -> None:
    seen: list[bool] = []

    class Importer:
        def run(self, path: Path) -> ChartImage:
            seen.append(QApplication.overrideCursor() is not None)
            return ChartImage(np.full((20, 20, 3), 255, np.uint8), ChartKind.IMAGE)

    window._chart_importer = Importer()  # type: ignore[assignment]

    window._import_file(Path("flor.png"))

    assert seen == [True]
    assert QApplication.overrideCursor() is None


def test_the_help_tells_about_threads_and_backup(qapp: QApplication) -> None:
    page = HelpPage()

    texts = [label.text() for label in page.findChildren(type(page.heading))]

    assert "Linhas" in texts
    assert "Backup" in texts


def test_the_new_folder_window_asks_for_a_name(qapp: QApplication) -> None:
    dialog = FolderNameDialog()

    dialog.field.setText("  ")
    dialog.accept()

    assert dialog.result() != FolderNameDialog.DialogCode.Accepted
    assert not dialog.error.isHidden()
    assert dialog.error.text() == "Digite um nome."
    dialog.field.setText("Natal")
    dialog.accept()
    assert dialog.result() == FolderNameDialog.DialogCode.Accepted


def test_the_last_step_says_the_name_is_missing(qapp: QApplication) -> None:
    wizard = ImportWizard()

    wizard.show_project_details("", [(None, "Sem pasta")], None)
    assert not wizard.name_message.isHidden()
    wizard.name_edit.setText("Toalha")

    assert wizard.name_message.isHidden()


def test_minus_is_off_at_zero_skeins(qapp: QApplication) -> None:
    page = ThreadsPage()
    thread = Thread("Anchor", "1", (200, 10, 10))
    page.show_catalog([thread], [Stock(0, 2)])
    minus, plus = page.step_buttons(0)

    assert not minus.isEnabled()
    assert plus.isEnabled()
    page.show_stock(thread, Stock(1))
    assert minus.isEnabled()


def test_the_credit_is_called_designer_and_source(window: MainWindow) -> None:
    dialog = CreditDialog(DesignerCredit("", ""))

    assert dialog.windowTitle() == "Designer e fonte"
    assert window.project_page.credit_button.text() == "Designer e fonte"


@pytest.mark.parametrize(("height", "ringed"), [(1400, False), (300, True)])
def test_the_welcome_texts_are_framed_only_when_they_scroll(
    qapp: QApplication, height: int, ringed: bool
) -> None:
    dialog = WelcomeDialog()
    dialog.resize(880, height)
    dialog.show()
    dialog.activateWindow()
    qapp.processEvents()
    scroll = dialog.findChild(QScrollArea, "pageScroll")
    assert scroll is not None
    assert dialog.import_button.hasFocus()

    scroll.setFocus(Qt.FocusReason.TabFocusReason)
    qapp.processEvents()

    assert (scroll.verticalScrollBar().maximum() > 0) is ringed
    assert (scroll.findChild(QWidget, "focusRing") is not None) is ringed
    dialog.close()
