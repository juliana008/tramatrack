"""Small widget factories shared by the screens."""

from collections.abc import Iterator
from contextlib import contextmanager

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication, QLabel, QPushButton


@contextmanager
def wait_cursor() -> Iterator[None]:
    """Show the wait cursor while something slow runs."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def make_label(text: str, role: str | None = None) -> QLabel:
    """Create a label, optionally tagged with a style sheet role.

    Args:
        text: Text shown by the label.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new label.
    """
    label = QLabel(text)
    if role is not None:
        label.setProperty("role", role)
    return label


def make_button(text: str, role: str | None = None) -> QPushButton:
    """Create a push button, optionally tagged with a style sheet role.

    Args:
        text: Text shown on the button.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new button.
    """
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if role is not None:
        button.setProperty("role", role)
    return button


class SegmentButton(QPushButton):
    """One choice of a segmented control, bold when chosen.

    Qt measures a button with its normal font, which would cut the bold text.
    """

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Return a size that fits the text in bold.

        Returns:
            The preferred size.
        """
        hint = super().sizeHint()
        font = QFont(self.font())
        font.setBold(True)
        width = QFontMetrics(font).horizontalAdvance(self.text()) + 40
        return QSize(max(hint.width(), width), hint.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Never get narrower than the preferred size.

        Returns:
            The same as sizeHint.
        """
        return self.sizeHint()
