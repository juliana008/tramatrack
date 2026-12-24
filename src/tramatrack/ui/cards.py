"""White cards in scrollable pages, used by Configurações and Ajuda."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from tramatrack.ui.widgets import make_label


def make_card(title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Create a white card.

    Args:
        title: Heading of the card, if any.

    Returns:
        The card and the layout to fill.
    """
    card = QFrame()
    card.setObjectName("settingsCard")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(12)
    if title is not None:
        layout.addWidget(make_label(title, "settings-title"))
    return card, layout


def add_text(layout: QVBoxLayout, text: str, role: str | None = None) -> None:
    """Add a paragraph that wraps.

    Args:
        layout: Where to add it.
        text: The paragraph.
        role: Style sheet role.
    """
    label = make_label(text, role)
    label.setWordWrap(True)
    layout.addWidget(label)


def make_scroll(content: QWidget) -> QScrollArea:
    """Put a widget in a scroll area without frame.

    Args:
        content: Widget that may be taller than the window.

    Returns:
        The scroll area.
    """
    scroll = QScrollArea()
    scroll.setObjectName("pageScroll")
    scroll.setFrameShape(QFrame.Shape.NoFrame)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    scroll.setWidget(content)
    return scroll
