"""Bar chart "Pontos por sessão" of the history page (RF36)."""

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
)
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QWidget

from tramatrack.ui.style import ACCENT, MUTED, TEXT

WIDTH = 860
PLOT_HEIGHT = 250
SCROLL_BAR_HEIGHT = 16
LEFT = 44
"""Room for the numbers of the vertical axis, which do not scroll."""

RIGHT = 20
TOP = 12
BASE = 218
"""Height of the zero line."""

SLOT = 72
"""Width of each session: 11 of them fill the chart, as in the prototype."""

BAR_WIDTH = 36
BAR = "#D4B3A2"
GRID_LINE = "#E8E0D2"
ZERO_LINE = "#C9BBA4"


@dataclass(frozen=True)
class SessionBar:
    """What the chart draws for one session.

    Attributes:
        day: Date written under the bar.
        stitches: Height of the bar.
    """

    day: str
    stitches: int


def axis_top(largest: int) -> int:
    """Return the top value of the vertical axis: 10, 20, 50, 100 and so on.

    Args:
        largest: Largest value drawn.

    Returns:
        The first of those round values that is not below the largest.
    """
    scale = 10
    while True:
        for step in (1, 2, 5):
            if step * scale >= largest:
                return step * scale
        scale *= 10


class SessionChart(QAbstractScrollArea):
    """One bar for each session, oldest first, scrolled to the most recent."""

    hovered = Signal(int)
    """Emitted with the position of the bar under the pointer."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the empty chart.

        Args:
            parent: Widget that owns the chart.
        """
        super().__init__(parent)
        self.setObjectName("sessionChart")
        self.setAccessibleName("Pontos por sessão")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMaximumWidth(WIDTH)
        self.setFixedHeight(PLOT_HEIGHT + SCROLL_BAR_HEIGHT)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.horizontalScrollBar().setSingleStep(SLOT)
        self.bars: tuple[SessionBar, ...] = ()
        self.current = -1
        """Position of the highlighted bar, or -1 without bars."""

    def set_bars(self, bars: Sequence[SessionBar]) -> None:
        """Show other sessions, highlighting and scrolling to the last one.

        Args:
            bars: The sessions, oldest first.
        """
        self.bars = tuple(bars)
        self.current = len(self.bars) - 1
        self._update_range()
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().maximum())
        self.viewport().update()
        if self.bars:
            self.hovered.emit(self.current)

    def bar_rect(self, index: int) -> QRectF:
        """Return where a bar is drawn in the viewport, as scrolled now.

        Args:
            index: Position of the session.

        Returns:
            The rectangle of the bar.
        """
        top = axis_top(max((bar.stitches for bar in self.bars), default=0))
        height = self.bars[index].stitches / top * (BASE - TOP)
        center = LEFT + SLOT * (index + 0.5) - self.horizontalScrollBar().value()
        return QRectF(center - BAR_WIDTH / 2, BASE - height, BAR_WIDTH, height)

    def _update_range(self) -> None:
        bar = self.horizontalScrollBar()
        visible = max(self.viewport().width() - LEFT - RIGHT, 0)
        bar.setPageStep(visible)
        bar.setRange(0, max(SLOT * len(self.bars) - visible, 0))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the most recent session in view when it already was.

        Args:
            event: The resize event.
        """
        bar = self.horizontalScrollBar()
        at_end = bar.value() == bar.maximum()
        self._update_range()
        if at_end:
            bar.setValue(bar.maximum())

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 (Qt name)
        """Redraw everything: the vertical axis stays where it is.

        Args:
            dx: Horizontal movement.
            dy: Vertical movement.
        """
        self.viewport().update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Highlight the session under the pointer.

        Args:
            event: The mouse event.
        """
        x = event.position().x()
        if not LEFT <= x < self.viewport().width() - RIGHT:
            return
        index = int((x - LEFT + self.horizontalScrollBar().value()) // SLOT)
        if index < len(self.bars) and index != self.current:
            self.current = index
            self.viewport().update()
            self.hovered.emit(index)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Draw the axis, the bars and their dates.

        Args:
            event: The paint event.
        """
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPixelSize(13)
        painter.setFont(font)
        end = self.viewport().width() - RIGHT
        top = axis_top(max((bar.stitches for bar in self.bars), default=0))
        for value in (0, top // 2, top):
            y = BASE - value / top * (BASE - TOP)
            color = ZERO_LINE if value == 0 else GRID_LINE
            painter.fillRect(QRectF(LEFT, y, end - LEFT, 1), QColor(color))
            painter.setPen(QColor(MUTED))
            painter.drawText(
                QRectF(0, y - 9, 32, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(value),
            )
        painter.setClipRect(QRectF(LEFT, 0, end - LEFT, PLOT_HEIGHT))
        for index, session in enumerate(self.bars):
            rect = self.bar_rect(index)
            if rect.right() < LEFT or rect.left() > end:
                continue
            on = index == self.current
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT if on else BAR))
            # Rounded only at the top: the lower corners go below the clip.
            painter.save()
            painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
            painter.drawRoundedRect(rect.adjusted(0, 0, 0, 3), 3, 3)
            painter.restore()
            font.setBold(on)
            painter.setFont(font)
            painter.setPen(QColor(TEXT if on else MUTED))
            painter.drawText(
                QRectF(rect.center().x() - SLOT / 2, BASE + 8, SLOT, 20),
                Qt.AlignmentFlag.AlignCenter,
                session.day,
            )
