from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QWheelEvent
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


def test_ctrl_and_the_wheel_zoom_in_and_out(qapp: QApplication) -> None:
    view = _view()
    start = view.zoom

    _wheel(view, Qt.KeyboardModifier.ControlModifier)
    assert view.zoom > start
    assert not view.fitted
    _wheel(view, Qt.KeyboardModifier.ControlModifier, notches=-2)
    assert view.zoom < start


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
