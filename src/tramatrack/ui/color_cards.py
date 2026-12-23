"""The cards of the side panel: how much of each color is done (RF30)."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.progress import StitchCount, StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_view import ink_for
from tramatrack.ui.widgets import make_label

SWATCH = 32


def card_title(color: ChartColor) -> str:
    """Name a color the way the thread is bought: brand and code.

    Args:
        color: The color of the chart.

    Returns:
        "Anchor 00398", or the color name when brand and code are unknown.
    """
    return f"{color.brand} {color.code}".strip() or color.name


def count_text(count: StitchCount) -> str:
    """Write how many stitches are done.

    Args:
        count: Stitches done and in all.

    Returns:
        "<done> de <total>".
    """
    return f"{count.done} de {count.total}"


class Swatch(QWidget):
    """A square of the color with its symbol on it."""

    def __init__(self, color: ChartColor) -> None:
        """Build the swatch.

        Args:
            color: The color to show.
        """
        super().__init__()
        self._color = color
        self.setFixedSize(SWATCH, SWATCH)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Paint the color and its symbol.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        rgb = self._color.rgb
        painter.setPen(QColor(0, 0, 0, 60))
        painter.setBrush(QColor(*rgb))
        painter.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 5, 5)
        painter.setPen(QColor(ink_for(rgb)))
        font = QFont(self.font())
        font.setPixelSize(18)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._color.symbol)


def _bar(role: str, height: int) -> QProgressBar:
    bar = QProgressBar()
    bar.setProperty("role", role)
    bar.setTextVisible(False)
    bar.setFixedHeight(height)
    bar.setRange(0, 100)
    return bar


class ColorCard(QFrame):
    """One color: swatch, thread, count and a progress bar."""

    def __init__(self, color: ChartColor) -> None:
        """Build the card of one color.

        Args:
            color: The color shown.
        """
        super().__init__()
        self.setObjectName("colorCard")
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(10)
        outer.addWidget(Swatch(color), 0, Qt.AlignmentFlag.AlignTop)
        column = QVBoxLayout()
        column.setSpacing(2)
        top = QHBoxLayout()
        self.title_label = make_label(card_title(color), "card-title")
        self.percent_label = make_label("0%", "card-title")
        top.addWidget(self.title_label, 1)
        top.addWidget(self.percent_label)
        middle = QHBoxLayout()
        self.name_label = make_label(color.name, "hint")
        self.count_label = make_label("", "hint")
        middle.addWidget(self.name_label, 1)
        middle.addWidget(self.count_label)
        self.bar = _bar("card-bar", 5)
        column.addLayout(top)
        column.addLayout(middle)
        column.addWidget(self.bar)
        outer.addLayout(column, 1)

    def show_count(self, count: StitchCount) -> None:
        """Show how much of the color is done.

        Args:
            count: Stitches done and in all.
        """
        self.percent_label.setText(f"{count.percent}%")
        self.count_label.setText(count_text(count))
        self.bar.setValue(count.percent)
        self.setAccessibleName(
            f"{self.title_label.text()}, {self.name_label.text()}: "
            f"{count.done} de {count.total}, {count.percent}% concluído, "
            f"faltam {count.missing}"
        )


class ColorCards(QWidget):
    """The cards of every color of the chart, and the total of the project."""

    def __init__(self) -> None:
        """Start with no cards."""
        super().__init__()
        self._cards: dict[int, ColorCard] = {}
        self._progress: StitchProgress | None = None
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(8)
        self.heading = make_label("CORES", "section")
        self._column.addWidget(self.heading)
        inner = QWidget()
        self._cards_layout = QVBoxLayout(inner)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(8)
        self._cards_layout.addStretch(1)
        scroll = QScrollArea()
        scroll.setObjectName("cardsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(inner)
        self._column.addWidget(scroll, 1)
        self.project_title = make_label("Projeto", "card-title")
        self.project_count = make_label("", "hint")
        self.project_bar = _bar("project-bar", 6)
        head = QHBoxLayout()
        head.addWidget(self.project_title, 1)
        head.addWidget(self.project_count)
        self._column.addLayout(head)
        self._column.addWidget(self.project_bar)

    @property
    def cards(self) -> dict[int, ColorCard]:
        """The cards by color index, without the fabric."""
        return self._cards

    def set_chart(
        self, chart: StitchChart | None, progress: StitchProgress | None
    ) -> None:
        """Make one card for each color to stitch.

        Args:
            chart: The chart, or None to show nothing.
            progress: The stitches done.
        """
        for card in self._cards.values():
            card.setParent(None)
            card.deleteLater()
        self._cards = {}
        self._progress = progress
        if chart is not None:
            for index, color in enumerate(chart.colors):
                if not color.fabric:
                    card = ColorCard(color)
                    self._cards[index] = card
                    self._cards_layout.insertWidget(len(self._cards) - 1, card)
        self.refresh()

    def refresh(self) -> None:
        """Show the current counts."""
        progress = self._progress
        if progress is None:
            self.project_count.setText("")
            self.project_bar.setValue(0)
            return
        for index, card in self._cards.items():
            card.show_count(progress.count_of_color(index))
        total = progress.count_all()
        self.project_count.setText(f"{count_text(total)} · {total.percent}%")
        self.project_bar.setValue(total.percent)
