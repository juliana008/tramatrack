"""The cards of the side panel: how much of each color is done (RF30)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.progress import StitchCount, StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_view import ink_for
from tramatrack.ui.widgets import make_button, make_label

SWATCH = 32
CARD_HEIGHT = 64
"""Height of a color card; the list scrolls instead of squeezing the cards."""
ACTIVE_CARD_HEIGHT = 96
"""Height of the card of the active color, which has one more button."""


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


class ColorCard(QPushButton):
    """One color: swatch, thread, count and a progress bar.

    It is a button: a click chooses the color, and it looks pressed while the
    color is the active one.
    """

    def __init__(self, color: ChartColor) -> None:
        """Build the card of one color.

        Args:
            color: The color shown.
        """
        super().__init__()
        self.setObjectName("colorCard")
        self.setCheckable(True)
        self.setFixedHeight(CARD_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 8, 10, 8)
        outer.setSpacing(10)
        swatch = Swatch(color)
        outer.addWidget(swatch, 0, Qt.AlignmentFlag.AlignTop)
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
        self.line_button = make_button("Trocar linha", "card-line")
        self.line_button.setAccessibleName(f"Trocar a linha de {color.name}")
        self.line_button.hide()
        column.addWidget(self.line_button, 0, Qt.AlignmentFlag.AlignRight)
        self.toggled.connect(self._show_line_button)
        outer.addLayout(column, 1)
        transparent: tuple[QWidget, ...] = (
            swatch,
            self.title_label,
            self.percent_label,
            self.name_label,
            self.count_label,
            self.bar,
        )
        for child in transparent:
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def _show_line_button(self, active: bool) -> None:
        self.setFixedHeight(ACTIVE_CARD_HEIGHT if active else CARD_HEIGHT)
        # The style sheet sets the height too, so it has to be applied again.
        self.setProperty("tall", active)
        self.style().unpolish(self)
        self.style().polish(self)
        self.line_button.setVisible(active)

    def show_color(self, color: ChartColor) -> None:
        """Take the new thread of the color.

        Args:
            color: The color, with the same name, symbol and tone.
        """
        self.title_label.setText(card_title(color))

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
    """The cards of every color of the chart, and the total of the project.

    One color can be the active one (RF31). A click on a card makes it
    active, a second click on it, or the "Todas as cores" button, leaves no
    color active.
    """

    active_changed = Signal(object)
    """Emitted with the index of the active color, or None for all colors."""

    line_requested = Signal(int)
    """Emitted with the index of a color whose thread the person wants to
    change (RF20)."""

    def __init__(self) -> None:
        """Start with no cards and no active color."""
        super().__init__()
        self._cards: dict[int, ColorCard] = {}
        self._active: int | None = None
        self._progress: StitchProgress | None = None
        self._column = QVBoxLayout(self)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(8)
        self.heading = make_label("CORES", "section")
        self.all_button = make_button("Todas as cores", "all-colors")
        self.all_button.setCheckable(True)
        self.all_button.setChecked(True)
        self.all_button.clicked.connect(lambda _=False: self.set_active(None))
        head_row = QHBoxLayout()
        head_row.addWidget(self.heading, 1)
        head_row.addWidget(self.all_button)
        self._column.addLayout(head_row)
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

    @property
    def active(self) -> int | None:
        """The index of the active color, or None when all colors are shown."""
        return self._active

    def set_active(self, index: int | None) -> None:
        """Choose the active color, or none.

        Args:
            index: Index of a color to stitch, or None for all colors. An
                index with no card is taken as None.
        """
        if index not in self._cards:
            index = None
        for card_index, card in self._cards.items():
            card.setChecked(card_index == index)
        self.all_button.setChecked(index is None)
        if index != self._active:
            self._active = index
            self.active_changed.emit(index)

    def _clicked(self, index: int) -> None:
        self.set_active(None if index == self._active else index)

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
        self.set_active(None)
        if chart is not None:
            for index, color in enumerate(chart.colors):
                if not color.fabric:
                    card = ColorCard(color)
                    self._cards[index] = card
                    card.clicked.connect(lambda _=False, i=index: self._clicked(i))
                    card.line_button.clicked.connect(
                        lambda _=False, i=index: self.line_requested.emit(i)
                    )
                    self._cards_layout.insertWidget(len(self._cards) - 1, card)
        self.refresh()

    def show_color(self, index: int, color: ChartColor) -> None:
        """Take the new thread of one color.

        Args:
            index: Index of the color in the chart.
            color: The color with its new thread.
        """
        card = self._cards.get(index)
        if card is not None:
            card.show_color(color)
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
