"""Small widget factories shared by the screens."""

from collections.abc import Iterator
from contextlib import contextmanager

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QLabel,
    QPushButton,
    QWidget,
)

from tramatrack.ui.style import BASE_TEXT_PX, FOCUS, STRONG_BORDER, TEXT

SWITCH = QSize(44, 24)
"""Size of the track of a switch."""
KNOB = 18
SWITCH_GAP = 12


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


def scaled_px(widget: QWidget, size: int) -> int:
    """Grow a painted text size with the "Tamanho do texto" setting (RNF10).

    Args:
        widget: Widget that paints the text; its font follows the setting.
        size: Size in pixels in the prototype.

    Returns:
        The size in pixels to paint with.
    """
    widget.ensurePolished()
    base = widget.font().pixelSize()
    return round(size * base / BASE_TEXT_PX) if base > 0 else size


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


BRAND_TEXT_WIDTH = 160
"""Widest the name of a brand gets in its button, before it is cut."""


def make_brand_button(brand: str) -> SegmentButton:
    """Create the button of a brand of thread, one choice among others.

    Args:
        brand: Name of the brand, which the person may have typed.

    Returns:
        The new button.
    """
    button = SegmentButton("")
    text = button.fontMetrics().elidedText(
        brand, Qt.TextElideMode.ElideRight, BRAND_TEXT_WIDTH
    )
    # A single "&" would be taken as a keyboard shortcut.
    button.setText(text.replace("&", "&&"))
    button.setToolTip(brand if text != brand else "")
    button.setAccessibleName(brand)
    button.setProperty("role", "choice")
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.setCheckable(True)
    return button


class Switch(QAbstractButton):
    """An on and off switch with its label beside it."""

    def __init__(self, text: str) -> None:
        """Build the switch, off.

        Args:
            text: What it turns on.
        """
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Return room for the track and the label on one line.

        Returns:
            The preferred size.
        """
        metrics = self.fontMetrics()
        width = SWITCH.width() + SWITCH_GAP + metrics.horizontalAdvance(self.text())
        return QSize(width + 2, max(SWITCH.height(), metrics.height()) + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Let the label wrap in a small window.

        Returns:
            Room for the track, a short label and a second line.
        """
        return QSize(200, max(SWITCH.height(), 2 * self.fontMetrics().height()) + 4)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Paint the track, the knob and the label.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        top = (self.height() - SWITCH.height()) / 2
        track = QRectF(1, top, SWITCH.width(), SWITCH.height())
        painter.setPen(QPen(QColor(TEXT), 1) if self.hasFocus() else Qt.PenStyle.NoPen)
        painter.setBrush(QColor(FOCUS if self.isChecked() else STRONG_BORDER))
        painter.drawRoundedRect(track, track.height() / 2, track.height() / 2)
        margin = (SWITCH.height() - KNOB) / 2
        left = track.right() - margin - KNOB if self.isChecked() else 1 + margin
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QRectF(left, top + margin, KNOB, KNOB))
        painter.setPen(QColor(TEXT))
        start = SWITCH.width() + SWITCH_GAP
        painter.drawText(
            self.rect().adjusted(start, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            self.text(),
        )
