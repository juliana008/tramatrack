"""The charts of the history page, per session or per day (RF36, RF37)."""

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QResizeEvent,
)
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QWidget

from tramatrack.ui.style import ACCENT, MUTED, SURFACE, TEXT
from tramatrack.ui.widgets import scaled_px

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
"""Width of each session or day: 11 of them fill the chart, as in the prototype."""

BAR_WIDTH = 36
BAR = "#D4B3A2"
GRID_LINE = "#E8E0D2"
ZERO_LINE = "#C9BBA4"
AREA_OPACITY = 20
"""Opacity, out of 255, of the area under the progress curve."""

DOT_RADIUS = 5
CURRENT_DOT_RADIUS = 7


@dataclass(frozen=True)
class SessionValue:
    """What a chart draws for one session or day.

    Attributes:
        day: Date written under the value.
        stitches: Stitches of the session, or the share of the project in the
            unit of the chart that draws it.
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


class HistoryChart(QAbstractScrollArea):
    """One value for each session, oldest first, scrolled to the most recent.

    Subclasses draw the values; the axis, dates, scrolling and highlight are
    here, so the charts line up.
    """

    hovered = Signal(int)
    """Emitted with the position of the session under the pointer."""

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        """Build the empty chart.

        Args:
            name: Accessible name of the chart.
            parent: Widget that owns the chart.
        """
        super().__init__(parent)
        self.setObjectName("sessionChart")
        self.setAccessibleName(name)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMaximumWidth(WIDTH)
        self.setFixedHeight(PLOT_HEIGHT + SCROLL_BAR_HEIGHT)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.horizontalScrollBar().setSingleStep(SLOT)
        self.values: tuple[SessionValue, ...] = ()
        self.current = -1
        """Position of the highlighted session, or -1 without sessions."""

    def set_values(self, values: Sequence[SessionValue]) -> None:
        """Show other sessions, highlighting and scrolling to the last one.

        Args:
            values: The sessions, oldest first.
        """
        self.values = tuple(values)
        self.current = len(self.values) - 1
        self._update_range()
        self.horizontalScrollBar().setValue(self.horizontalScrollBar().maximum())
        self.viewport().update()

    def highlight(self, index: int) -> None:
        """Highlight one session.

        Args:
            index: Position of the session.
        """
        self.current = index
        self.viewport().update()

    def center(self, index: int) -> float:
        """Return the horizontal middle of a session, as scrolled now.

        Args:
            index: Position of the session.

        Returns:
            The position in the viewport.
        """
        return LEFT + SLOT * (index + 0.5) - self.horizontalScrollBar().value()

    def height_of(self, value: int) -> float:
        """Return the vertical position of a value in the viewport.

        Args:
            value: Number of stitches.

        Returns:
            The position, measured from the top.
        """
        return BASE - value / self._top() * (BASE - TOP)

    def _axis_text(self, value: int) -> str:
        """What is written beside a line of the vertical axis."""
        return str(value)

    def _top(self) -> int:
        return axis_top(max((v.stitches for v in self.values), default=0))

    def _update_range(self) -> None:
        bar = self.horizontalScrollBar()
        visible = max(self.viewport().width() - LEFT - RIGHT, 0)
        bar.setPageStep(visible)
        bar.setRange(0, max(SLOT * len(self.values) - visible, 0))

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
        if index < len(self.values) and index != self.current:
            self.highlight(index)
            self.hovered.emit(index)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Draw the axis, the values and their dates.

        Args:
            event: The paint event.
        """
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        font = QFont(self.font())
        font.setPixelSize(scaled_px(self, 13))
        painter.setFont(font)
        end = self.viewport().width() - RIGHT
        top = self._top()
        for value in (0, top // 2, top):
            y = self.height_of(value)
            color = ZERO_LINE if value == 0 else GRID_LINE
            painter.fillRect(QRectF(LEFT, y, end - LEFT, 1), QColor(color))
            painter.setPen(QColor(MUTED))
            painter.drawText(
                QRectF(0, y - 9, LEFT - 6, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                self._axis_text(value),
            )
        painter.setClipRect(QRectF(LEFT, 0, end - LEFT, PLOT_HEIGHT))
        painter.save()
        self._draw_values(painter)
        painter.restore()
        for index, session in enumerate(self.values):
            x = self.center(index)
            if x + SLOT / 2 < LEFT or x - SLOT / 2 > end:
                continue
            on = index == self.current
            font.setBold(on)
            painter.setFont(font)
            painter.setPen(QColor(TEXT if on else MUTED))
            painter.drawText(
                QRectF(x - SLOT / 2, BASE + 8, SLOT, 20),
                Qt.AlignmentFlag.AlignCenter,
                session.day,
            )

    def _draw_values(self, painter: QPainter) -> None:
        raise NotImplementedError


class SessionChart(HistoryChart):
    """Chart "Pontos por sessão": one bar for each session."""

    def __init__(
        self, parent: QWidget | None = None, name: str = "Pontos por sessão"
    ) -> None:
        """Build the empty chart.

        Args:
            parent: Widget that owns the chart.
            name: Accessible name of the chart.
        """
        super().__init__(name, parent)

    def bar_rect(self, index: int) -> QRectF:
        """Return where a bar is drawn in the viewport, as scrolled now.

        Args:
            index: Position of the session.

        Returns:
            The rectangle of the bar.
        """
        y = self.height_of(self.values[index].stitches)
        left = self.center(index) - BAR_WIDTH / 2
        return QRectF(left, y, BAR_WIDTH, BASE - y)

    def _draw_values(self, painter: QPainter) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        for index in range(len(self.values)):
            rect = self.bar_rect(index)
            painter.setBrush(QColor(ACCENT if index == self.current else BAR))
            # Rounded only at the top: the lower corners go below the clip.
            painter.save()
            painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
            painter.drawRoundedRect(rect.adjusted(0, 0, 0, 3), 3, 3)
            painter.restore()


class PercentChart(HistoryChart):
    """Chart of the share of the project done up to each session, from 0 to 100.

    Its values are whole percents rather than stitches.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the empty chart.

        Args:
            parent: Widget that owns the chart.
        """
        super().__init__("Porcentagem concluída por sessão", parent)

    def point(self, index: int) -> QPointF:
        """Return where a session is on the curve, as scrolled now.

        Args:
            index: Position of the session.

        Returns:
            The point in the viewport.
        """
        return QPointF(self.center(index), self.height_of(self.values[index].stitches))

    def _draw_values(self, painter: QPainter) -> None:
        if not self.values:
            return
        points = [self.point(index) for index in range(len(self.values))]
        area = QColor(ACCENT)
        area.setAlpha(AREA_OPACITY)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(area)
        painter.drawPolygon(
            QPolygonF(
                [*points, QPointF(points[-1].x(), BASE), QPointF(points[0].x(), BASE)]
            )
        )
        pen = QPen(QColor(ACCENT), 2.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolyline(QPolygonF(points))
        painter.setPen(QPen(QColor(ACCENT), 2))
        for index, point in enumerate(points):
            on = index == self.current
            radius = (CURRENT_DOT_RADIUS if on else DOT_RADIUS) - 1
            painter.setBrush(QColor(ACCENT if on else SURFACE))
            painter.drawEllipse(point, radius, radius)

    def _axis_text(self, value: int) -> str:
        return f"{value}%"

    def _top(self) -> int:
        return 100


def tenths_text(tenths: int) -> str:
    """Write a percent given in tenths: 5 is "0,5%" and 20 is "2%".

    Args:
        tenths: Ten times the percent.

    Returns:
        The percent, with a decimal only when it has one.
    """
    whole, tenth = divmod(tenths, 10)
    return f"{whole},{tenth}%" if tenth else f"{whole}%"


class DailyPercentChart(SessionChart):
    """Chart of the share of the project done on each day.

    Its values are tenths of a percent: a day is often less than 1% of a
    large chart.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the empty chart.

        Args:
            parent: Widget that owns the chart.
        """
        super().__init__(parent, "Porcentagem concluída por dia")

    def _axis_text(self, value: int) -> str:
        return tenths_text(value)
