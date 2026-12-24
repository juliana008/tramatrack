"""Small list with the stitches of each color in the current session (RF35)."""

from collections.abc import Mapping, Sequence
from datetime import timedelta

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from tramatrack.domain.stitch_chart import ChartColor
from tramatrack.ui.color_cards import Swatch, card_title
from tramatrack.ui.widgets import make_label

WIDTH = 280
MAX_LIST_HEIGHT = 280
"""Height of the list before it scrolls, so it stays inside the window."""


def stitches_text(count: int) -> str:
    """Write a number of stitches, such as "1 ponto" or "8 pontos".

    Args:
        count: Number of stitches.

    Returns:
        The number followed by the word.
    """
    return f"{count} {'ponto' if abs(count) == 1 else 'pontos'}"


def time_text(duration: timedelta) -> str:
    """Write a time embroidering, such as "42 min" or "1 h 5 min".

    Args:
        duration: The time.

    Returns:
        The whole minutes, with hours from one hour on.
    """
    hours, minutes = divmod(int(duration.total_seconds()) // 60, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def session_text(duration: timedelta, stitches: int) -> str:
    """Write the line of the footer about the current session.

    Args:
        duration: Time embroidering, without the pauses.
        stitches: Stitches done; more unmarked than marked shows as zero.

    Returns:
        "Sessão atual: 42 min · 8 pontos", with hours from one hour on.
    """
    time = time_text(duration)
    return f"Sessão atual: {time} · {stitches_text(max(stitches, 0))}"


class SessionPopup(QFrame):
    """A pop-up list of the colors stitched in the session."""

    def __init__(
        self,
        colors: Sequence[ChartColor],
        stitches: Mapping[int, int],
        parent: QWidget | None = None,
    ) -> None:
        """Build the list, in the color order of the side panel.

        Args:
            colors: Colors of the chart.
            stitches: Stitches of the session by color index.
            parent: Widget the panel belongs to.
        """
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("sessionPopup")
        self.setAccessibleName("Pontos da sessão por cor")
        self.setFixedWidth(WIDTH)
        column = QVBoxLayout(self)
        column.setContentsMargins(12, 10, 12, 10)
        column.setSpacing(8)
        self.rows: list[tuple[str, str]] = []
        """Thread and stitches written on each line, in order."""
        content = QWidget()
        lines = QVBoxLayout(content)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(8)
        for index, color in enumerate(colors):
            if not stitches.get(index):
                continue
            title, count = card_title(color), stitches_text(stitches[index])
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(Swatch(color))
            row.addWidget(make_label(title, "card-title"), 1)
            row.addWidget(make_label(count, "footer"))
            lines.addLayout(row)
            self.rows.append((title, count))
        if not self.rows:
            column.addWidget(make_label("Nenhum ponto nesta sessão.", "footer"))
            return
        scroll = QScrollArea()
        scroll.setObjectName("cardsScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        scroll.setFixedHeight(min(content.sizeHint().height(), MAX_LIST_HEIGHT))
        column.addWidget(scroll)

    def popup_above(self, anchor: QWidget) -> None:
        """Show the list just above a widget, aligned to its left side.

        Args:
            anchor: The widget that was clicked.
        """
        self.adjustSize()
        self.move(anchor.mapToGlobal(QPoint(0, -self.height() - 6)))
        self.show()
