"""The ring around what has the keyboard focus (RNF10).

The style sheet replaces the frame of the buttons, and Qt then draws no focus
mark at all. Like a browser, the ring shows only for someone using the
keyboard: a click leaves the screen as the prototype.
"""

import shiboken6
from PySide6.QtCore import QEvent, QModelIndex, QObject, QRectF, Qt
from PySide6.QtGui import QColor, QFocusEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QMenu,
    QScrollArea,
    QWidget,
)

from tramatrack.ui.style import FOCUS

WIDTH = 2
"""Thickness of the sage line; a white one of 1 px runs inside it, so the ring
also shows on sage and dark backgrounds."""
OUTSIDE = 4
"""How far around a check box the ring goes, so the box is not covered."""

RING_ONLY_WHEN_SCROLLABLE = "ringOnlyWhenScrollable"
"""Property of a scroll area that gets no ring while all of it shows."""

_KEYBOARD_REASONS = (
    Qt.FocusReason.TabFocusReason,
    Qt.FocusReason.BacktabFocusReason,
    Qt.FocusReason.ShortcutFocusReason,
)


class _Ring(QWidget):
    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self.setObjectName("focusRing")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect())
        for color, width, inset in ((FOCUS, WIDTH, 1.0), ("#FFFFFF", 1, 2.5)):
            painter.setPen(QPen(QColor(color), width))
            painter.drawRoundedRect(area.adjusted(inset, inset, -inset, -inset), 7, 7)


class FocusRing(QObject):
    """Follow the keyboard focus of the whole application with one ring.

    The ring is a child of the focused widget, so it scrolls, hides and is
    clipped with it. In a table it goes around the current cell.
    """

    def __init__(self, app: QApplication) -> None:
        """Start watching the events of the application.

        Args:
            app: The running application.
        """
        super().__init__(app)
        self.setObjectName("focusRingFilter")
        self._keyboard = False
        self._ring: _Ring | None = None
        self._target: QWidget | None = None
        app.installEventFilter(self)
        app.focusChanged.connect(self._keep_tabbable)

    @property
    def ring(self) -> QWidget | None:
        """The ring shown now, or None."""
        ring = self._ring
        return ring if ring is not None and shiboken6.isValid(ring) else None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Show, move or remove the ring; no event is consumed.

        Args:
            watched: Where the event goes.
            event: The event.

        Returns:
            Always False.
        """
        kind = event.type()
        if kind == QEvent.Type.KeyPress:
            self._keyboard = True
        elif kind == QEvent.Type.MouseButtonPress:
            self._keyboard = False
            self._remove()
        elif not isinstance(watched, QWidget):
            return False
        elif kind == QEvent.Type.FocusIn and isinstance(event, QFocusEvent):
            reason = event.reason()
            if reason in _KEYBOARD_REASONS:
                self._keyboard = True
            if self._keyboard and not (
                isinstance(watched, QMenu) or _nothing_to_scroll(watched)
            ):
                self._attach(watched)
        elif kind == QEvent.Type.FocusOut and watched is self._target:
            self._remove()
        elif kind == QEvent.Type.Resize and watched is self._target:
            self._place()
        return False

    def _keep_tabbable(self, old: QWidget | None, new: QWidget | None) -> None:
        """Keep every button of an exclusive group reachable with Tab.

        When one of them gets the focus, Qt takes the ones not chosen out of
        the Tab order, leaving only the arrow keys, which nothing on the
        screen tells.
        """
        if isinstance(new, QAbstractButton) and new.group() is not None:
            for button in new.group().buttons():
                button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def _attach(self, target: QWidget) -> None:
        self._remove()
        _reveal(target)
        self._target = target
        host = target
        if isinstance(target, QAbstractItemView):
            host = target.viewport()
            target.selectionModel().currentChanged.connect(self._moved)
        elif isinstance(target, QCheckBox):
            host = target.parentWidget() or target
        self._ring = _Ring(host)
        self._place()

    def _moved(self, current: QModelIndex, previous: QModelIndex) -> None:
        self._place()

    def _place(self) -> None:
        ring, target = self.ring, self._target
        if ring is None or target is None or not shiboken6.isValid(target):
            return
        host = ring.parentWidget()
        if isinstance(target, QAbstractItemView):
            index = target.currentIndex()
            if not index.isValid():
                ring.hide()
                return
            ring.setGeometry(target.visualRect(index))
        elif host is target:
            ring.setGeometry(target.rect())
        else:
            around = target.geometry().adjusted(-OUTSIDE, -OUTSIDE, OUTSIDE, OUTSIDE)
            ring.setGeometry(around)
        ring.raise_()
        ring.show()

    def _remove(self) -> None:
        target = self._target
        if isinstance(target, QAbstractItemView) and shiboken6.isValid(target):
            target.selectionModel().currentChanged.disconnect(self._moved)
        ring = self.ring
        if ring is not None:
            ring.hide()
            ring.setParent(None)
            ring.deleteLater()
        self._ring = self._target = None


def _nothing_to_scroll(widget: QWidget) -> bool:
    return (
        isinstance(widget, QScrollArea)
        and bool(widget.property(RING_ONLY_WHEN_SCROLLABLE))
        and widget.verticalScrollBar().maximum() == 0
    )


def _reveal(widget: QWidget) -> None:
    """Scroll a list to a button in its cells; Qt does not do it by itself."""
    viewport = widget.parentWidget()
    while viewport is not None:
        view = viewport.parentWidget()
        if isinstance(view, QAbstractItemView) and view.viewport() is viewport:
            index = view.indexAt(widget.mapTo(viewport, widget.rect().center()))
            if index.isValid():
                view.scrollTo(index)
            return
        viewport = view


def install_focus_ring(app: QApplication) -> FocusRing:
    """Return the focus ring of the application, creating it the first time.

    Args:
        app: The running application.

    Returns:
        The ring that follows the keyboard focus.
    """
    existing = app.findChild(FocusRing, "focusRingFilter")
    return existing or FocusRing(app)
