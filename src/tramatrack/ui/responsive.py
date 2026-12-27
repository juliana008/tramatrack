"""Pieces that rearrange themselves when the window gets small."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QLayout,
    QLayoutItem,
    QSizePolicy,
    QStackedWidget,
    QWidget,
)

MINIMUM_WINDOW = QSize(680, 500)
"""Smallest window: half of a 1366 pixel wide screen."""

NARROW_PAGE = 900
"""A page narrower than this gets smaller margins and side columns."""


class WrappingRow(QFrame):
    """Two groups side by side, or one below the other when they do not fit."""

    def __init__(self, left: QWidget, right: QWidget) -> None:
        """Build the row.

        Args:
            left: Group kept on the left, or on top.
            right: Group pushed to the right, or below.
        """
        super().__init__()
        self._left = left
        self._right = right
        self._row = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self._row.setContentsMargins(20, 10, 20, 10)
        self._row.setSpacing(8)
        for group in (left, right):
            group.setSizePolicy(
                QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred
            )
        self._row.addWidget(left, 0, Qt.AlignmentFlag.AlignLeft)
        self._row.addStretch(1)
        self._row.addWidget(right, 0, Qt.AlignmentFlag.AlignRight)

    @property
    def wrapped(self) -> bool:
        """Whether the second group is below the first one."""
        return self._row.direction() == QBoxLayout.Direction.TopToBottom

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Stack the groups when they do not fit side by side.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        margins = self._row.contentsMargins()
        needed = (
            self._left.sizeHint().width()
            + self._right.sizeHint().width()
            + margins.left()
            + margins.right()
            + 2 * self._row.spacing()
        )
        direction = (
            QBoxLayout.Direction.LeftToRight
            if self.width() >= needed
            else QBoxLayout.Direction.TopToBottom
        )
        if direction != self._row.direction():
            self._row.setDirection(direction)
            self.updateGeometry()


class CurrentPageStack(QStackedWidget):
    """A stack of pages that asks only for the room of the page shown.

    A plain QStackedWidget asks for the size of its largest page, so in a
    scroll area a short page inherits the height of a long one and pushes its
    last controls out of sight.
    """

    def __init__(self) -> None:
        """Build an empty stack."""
        super().__init__()
        self.currentChanged.connect(lambda _index: self.updateGeometry())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Ask for the size of the page shown."""
        page = self.currentWidget()
        return super().sizeHint() if page is None else page.sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Need only what the page shown needs."""
        page = self.currentWidget()
        return super().minimumSizeHint() if page is None else page.minimumSizeHint()

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt name)
        """Whether the height of the page shown depends on its width."""
        page = self.currentWidget()
        return page is not None and page.hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt name)
        """Height the page shown needs at a width.

        Args:
            width: The width, in pixels.
        """
        page = self.currentWidget()
        return -1 if page is None else page.heightForWidth(width)


class FlowLayout(QLayout):
    """Items side by side, going to the next line when the width ends."""

    def __init__(self, parent: QWidget, spacing: int) -> None:
        """Build an empty layout.

        Args:
            parent: Widget that is laid out.
            spacing: Space between items and between lines.
        """
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setContentsMargins(0, 0, 0, 0)
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:  # noqa: N802 (Qt name)
        """Add an item at the end."""
        self._items.append(item)

    def count(self) -> int:
        """Return how many items there are."""
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:  # noqa: N802 (Qt name)
        """Return an item, or None past the end."""
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:  # noqa: N802 (Qt name)
        """Remove and return an item, or None past the end."""
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt name)
        """The height depends on how many items fit in a line."""
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt name)
        """Return the height needed at a width."""
        return self._arrange(QRect(0, 0, width, 0), move=False)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Ask for the size of the largest item."""
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802 (Qt name)
        """Need room for the largest item."""
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        return size

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802 (Qt name)
        """Place the items in the rectangle."""
        super().setGeometry(rect)
        self._arrange(rect, move=True)

    def _arrange(self, rect: QRect, move: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for item in self._items:
            size = item.sizeHint()
            if x > rect.x() and x + size.width() > rect.x() + rect.width():
                x, y, line = rect.x(), y + line + self.spacing(), 0
            if move:
                item.setGeometry(QRect(QPoint(x, y), size))
            x += size.width() + self.spacing()
            line = max(line, size.height())
        return y + line - rect.y()
