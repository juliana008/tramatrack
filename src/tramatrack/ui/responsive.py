"""Pieces that rearrange themselves when the window gets small."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QFrame, QSizePolicy, QWidget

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
