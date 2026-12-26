"""Warning before joining colors with different threads, with invented threads."""

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QMessageBox

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import COL_SELECT
from tramatrack.ui.main_window import MainWindow

WHITE = (255, 255, 255)
RED = (200, 30, 40)
NEAR_RED = (202, 32, 40)
SNOW = Thread("Anchor", "00901", (250, 250, 250))
BRICK = Thread("Anchor", "00902", (200, 30, 40))
FOUND = ChartColors((RED, NEAR_RED, WHITE), ((0, 1, 2),))
COLORS = ColorList.of(FOUND).with_threads([SNOW, BRICK])


def test_only_different_threads_are_listed() -> None:
    assert COLORS.differing_threads([0, 1]) == ()
    assert COLORS.differing_threads([2, 1, 0]) == ("Anchor 00902", "Anchor 00901")


def test_a_color_without_a_thread_is_left_out() -> None:
    assert COLORS.set_thread(2, None).differing_threads([0, 2]) == ()
    assert ColorList.of(FOUND).differing_threads([0, 2]) == ()


@pytest.fixture
def window(qapp: QApplication) -> MainWindow:
    main = MainWindow()
    main.color_list = COLORS
    main.import_wizard.color_step.show_colors(COLORS, Sensitivity())
    return main


def _tick(window: MainWindow, *rows: int) -> None:
    for row in rows:
        holder = window.import_wizard.color_step.table.cellWidget(row, COL_SELECT)
        box = holder.findChild(QCheckBox)
        assert box is not None
        box.setChecked(True)


def _answer(qapp: QApplication, button: str, seen: list[str]) -> None:
    def click() -> None:
        box = qapp.activeModalWidget()
        assert isinstance(box, QMessageBox)
        label = box.findChild(QLabel, "qt_msgbox_informativelabel")
        assert label is not None
        assert label.textFormat() == Qt.TextFormat.PlainText
        seen.extend((box.text(), box.informativeText()))
        next(b for b in box.buttons() if b.text() == button).click()

    QTimer.singleShot(0, click)


@pytest.mark.parametrize(
    ("button", "left"), [("Não juntar", 3), ("Juntar mesmo assim", 2)]
)
def test_the_merge_button_warns_about_different_threads(
    window: MainWindow, qapp: QApplication, button: str, left: int
) -> None:
    seen: list[str] = []
    _tick(window, 1, 2)
    _answer(qapp, button, seen)

    window.import_wizard.color_step.merge_button.click()

    name = COLORS.groups[1].name
    assert seen == [
        "Essas cores têm códigos diferentes",
        "Você marcou Anchor 00902, Anchor 00901. "
        f"Juntar faz todos esses pontos virarem “{name}” (Anchor 00902).",
    ]
    assert window.color_list is not None
    assert len(window.color_list.groups) == left
    if left == 3:
        assert window.import_wizard.color_step.selected_rows() == [1, 2]


@pytest.mark.parametrize(
    ("button", "left"), [("Não juntar", 3), ("Juntar mesmo assim", 2)]
)
def test_the_suggestion_of_similar_colors_warns_too(
    window: MainWindow, qapp: QApplication, button: str, left: int
) -> None:
    differing = COLORS.set_thread(1, SNOW)
    window.color_list = differing
    window.import_wizard.color_step.show_colors(differing, Sensitivity())
    seen: list[str] = []
    _answer(qapp, button, seen)

    window.import_wizard.color_step.similar_merge_button.click()

    assert seen[0] == "Essas cores têm códigos diferentes"
    assert window.color_list is not None
    assert len(window.color_list.groups) == left


def test_colors_of_the_same_thread_are_joined_without_asking(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*args: object) -> bool:
        raise AssertionError("asked")

    monkeypatch.setattr(window.import_wizard, "confirm_mixed_merge", fail)

    window.import_wizard.color_step.similar_merge_button.click()

    assert window.color_list is not None
    assert len(window.color_list.groups) == 2
