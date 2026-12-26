"""Checks of the accessibility requirement (RNF10)."""

from collections.abc import Iterator

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.domain.stash import Stock
from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import COL_COLOR, COL_LINE, COL_SYMBOL, ColorStep
from tramatrack.ui.focus_ring import FocusRing, install_focus_ring
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.style import (
    BACKGROUND,
    MUTED,
    STRONG_BORDER,
    SURFACE,
    style_sheet,
)
from tramatrack.ui.threads_page import COL_HAVE, ThreadsPage
from tramatrack.ui.widgets import Switch, scaled_px


@pytest.fixture
def ring(qapp: QApplication) -> FocusRing:
    return install_focus_ring(qapp)


@pytest.fixture
def page(qapp: QApplication) -> Iterator[QWidget]:
    widget = QWidget()
    layout = QVBoxLayout(widget)
    for name in ("first", "second"):
        button = QPushButton(name)
        button.setObjectName(name)
        layout.addWidget(button)
    layout.addWidget(QCheckBox("box"))
    widget.show()
    widget.activateWindow()
    qapp.processEvents()
    yield widget
    widget.close()


def _button(page: QWidget, name: str) -> QPushButton:
    button = page.findChild(QPushButton, name)
    assert button is not None
    return button


def test_the_ring_follows_the_keyboard(page: QWidget, ring: FocusRing) -> None:
    first, second = _button(page, "first"), _button(page, "second")

    # The first button may already have the focus of a new window.
    second.setFocus(Qt.FocusReason.TabFocusReason)
    first.setFocus(Qt.FocusReason.TabFocusReason)
    assert ring.ring is not None
    assert ring.ring.parentWidget() is first
    assert ring.ring.geometry() == first.rect()

    QTest.keyClick(first, Qt.Key.Key_Tab)
    assert ring.ring is not None
    assert ring.ring.parentWidget() is second


def test_a_click_shows_no_ring(page: QWidget, ring: FocusRing) -> None:
    _button(page, "second").setFocus(Qt.FocusReason.TabFocusReason)
    assert ring.ring is not None

    QTest.mouseClick(_button(page, "second"), Qt.MouseButton.LeftButton)

    assert ring.ring is None


def test_the_ring_goes_around_a_check_box(page: QWidget, ring: FocusRing) -> None:
    box = page.findChild(QCheckBox)
    assert box is not None

    box.setFocus(Qt.FocusReason.TabFocusReason)

    assert ring.ring is not None
    assert ring.ring.parentWidget() is page
    assert ring.ring.geometry().contains(box.geometry(), proper=True)


def test_chosen_and_other_buttons_are_all_reached_with_tab(
    qapp: QApplication, ring: FocusRing
) -> None:
    window = MainWindow()
    window.show()
    window.activateWindow()
    qapp.processEvents()
    buttons = list(window.sidebar.buttons.values())

    reached: list[QWidget] = []
    buttons[0].setFocus(Qt.FocusReason.TabFocusReason)
    for _ in buttons:
        focused = qapp.focusWidget()
        assert focused is not None
        reached.append(focused)
        QTest.keyClick(focused, Qt.Key.Key_Tab)

    assert all(button in reached for button in buttons[:3])
    window.close()
    window.deleteLater()


def test_the_color_list_works_without_a_mouse(
    qapp: QApplication, ring: FocusRing
) -> None:
    step = ColorStep()
    step.resize(1200, 700)
    step.show()
    step.activateWindow()
    colors = ColorList.of(
        ChartColors(((200, 10, 10), (10, 10, 200)), ((0, 0, 0, 1, 1),))
    )
    step.show_colors(colors, Sensitivity())
    qapp.processEvents()
    asked: list[int] = []
    step.line_requested.connect(asked.append)
    table = step.table

    assert table.focusPolicy() == Qt.FocusPolicy.TabFocus
    table.setFocus(Qt.FocusReason.TabFocusReason)
    assert (table.currentRow(), table.currentColumn()) == (0, COL_SYMBOL)
    assert ring.ring is not None
    assert ring.ring.parentWidget() is table.viewport()
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert step.picker is not None
    assert step.picker.isVisible()
    step.picker.close()

    table.setCurrentCell(1, COL_LINE)
    assert ring.ring.geometry() == table.visualRect(table.currentIndex())
    QTest.keyClick(table, Qt.Key.Key_Space)
    assert asked == [1]

    table.setCurrentCell(0, COL_COLOR)
    QTest.keyClick(table, Qt.Key.Key_Return)
    assert step.all_colors_button.isEnabled()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(5, 500))
    assert ring.ring is None
    step.close()


def test_tab_reaches_and_shows_every_button_of_a_long_list(
    qapp: QApplication, ring: FocusRing
) -> None:
    page = ThreadsPage()
    page.resize(1100, 500)
    page.show()
    page.activateWindow()
    threads = [Thread("Anchor", f"{n:05}", (n, n, n)) for n in range(1, 30)]
    page.show_catalog(threads, [Stock() for _ in threads])
    page.show_found(threads)
    qapp.processEvents()
    buttons = page.table.cellWidget(0, COL_HAVE).findChildren(QPushButton)
    buttons[0].setFocus(Qt.FocusReason.TabFocusReason)

    wanted = "Meada começada de Anchor 00029"
    for _ in range(3 * 29):
        focused = qapp.focusWidget()
        assert focused is not None
        if focused.accessibleName() == wanted:
            break
        QTest.keyClick(focused, Qt.Key.Key_Tab)

    last = qapp.focusWidget()
    assert last is not None
    assert last.accessibleName() == wanted
    assert not last.visibleRegion().isEmpty()
    page.close()


def test_painted_texts_grow_with_the_text_size(qapp: QApplication) -> None:
    widget = QWidget()
    assert scaled_px(widget, 12) == 12

    widget.setStyleSheet(style_sheet(1.2))

    assert scaled_px(widget, 12) == 14


def _contrast(first: str, second: str) -> float:
    def luminance(color: str) -> float:
        parts = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        r, g, b = (
            p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts
        )
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("background", [BACKGROUND, SURFACE, "#FFFFFF"])
def test_the_grey_text_is_readable(background: str) -> None:
    assert _contrast(MUTED, background) >= 4.5


@pytest.mark.parametrize("background", [BACKGROUND, SURFACE, "#FFFFFF"])
def test_the_darker_edges_and_tracks_can_be_seen(background: str) -> None:
    assert _contrast(STRONG_BORDER, background) >= 3
    sheet = style_sheet()
    for rule in ("QSlider::groove:horizontal", "QLineEdit#colorName {"):
        body = sheet.split(rule)[1].split("}")[0]
        assert STRONG_BORDER in body


def test_the_switched_off_switch_is_painted_darker(qapp: QApplication) -> None:
    switch = Switch("Ligar")
    switch.resize(switch.sizeHint())
    image = switch.grab().toImage()
    # A point of the track to the right of the knob.
    assert image.pixelColor(36, switch.height() // 2).name() == STRONG_BORDER.lower()
