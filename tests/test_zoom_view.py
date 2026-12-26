import pytest
from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsScene

from tramatrack.ui.zoom_view import ZoomButtons, ZoomView


def _view() -> ZoomView:
    view = ZoomView()
    scene = QGraphicsScene(view)
    scene.setSceneRect(QRectF(0, 0, 2000, 1500))
    scene.addRect(QRectF(0, 0, 2000, 1500))
    view.setScene(scene)
    view.resize(400, 300)
    view.show()
    view.fit()
    return view


def _wheel(view: ZoomView, modifiers: Qt.KeyboardModifier, notches: int = 1) -> None:
    center = QPointF(view.viewport().rect().center())
    event = QWheelEvent(
        center,
        view.viewport().mapToGlobal(center),
        QPoint(0, 0),
        QPoint(0, 120 * notches),
        Qt.MouseButton.NoButton,
        modifiers,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    view.wheelEvent(event)


def test_starts_with_the_whole_scene_in_sight(qapp: QApplication) -> None:
    view = _view()

    assert view.fitted
    assert view.zoom < 0.25


@pytest.mark.parametrize(
    "modifiers",
    [Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier],
)
def test_the_wheel_zooms_in_and_out(
    qapp: QApplication, modifiers: Qt.KeyboardModifier
) -> None:
    view = _view()
    start = view.zoom

    _wheel(view, modifiers)
    assert view.zoom > start
    assert not view.fitted
    _wheel(view, modifiers, notches=-2)
    assert view.zoom < start


@pytest.mark.parametrize(
    "button", [Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton]
)
def test_right_and_middle_buttons_drag_the_chart(
    qapp: QApplication, button: Qt.MouseButton
) -> None:
    view = _view()
    for _ in range(4):
        view.zoom_in()
    hbar, vbar = view.horizontalScrollBar(), view.verticalScrollBar()
    hbar.setValue(100)
    vbar.setValue(100)
    viewport = view.viewport()

    QTest.mousePress(viewport, button, pos=QPoint(200, 150))
    QTest.mouseMove(viewport, QPoint(170, 130))
    QTest.mouseRelease(viewport, button, pos=QPoint(170, 130))

    assert (hbar.value(), vbar.value()) == (130, 120)
    QTest.mouseMove(viewport, QPoint(100, 100))
    assert (hbar.value(), vbar.value()) == (130, 120)


def test_shift_and_the_wheel_scroll_sideways(qapp: QApplication) -> None:
    view = _view()
    for _ in range(4):
        view.zoom_in()
    bar = view.horizontalScrollBar()
    bar.setValue(bar.maximum() // 2)
    before = view.verticalScrollBar().value()

    _wheel(view, Qt.KeyboardModifier.ShiftModifier, notches=-1)

    assert bar.value() > bar.maximum() // 2
    assert view.verticalScrollBar().value() == before


def test_buttons_zoom_and_fit(qapp: QApplication) -> None:
    view = _view()
    buttons = ZoomButtons(view)
    start = view.zoom

    buttons.zoom_in_button.click()
    assert view.zoom > start
    buttons.fit_button.click()
    assert view.fitted
    assert abs(view.zoom - start) < 1e-6
