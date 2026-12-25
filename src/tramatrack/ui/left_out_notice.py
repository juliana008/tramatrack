"""Warning about the colors that are not counted (RF44, RF45)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea

from tramatrack.ui.widgets import make_button, make_label

NOTICE_HEIGHT = 72
"""Tallest the text gets before it scrolls."""


class LeftOutNotice(QFrame):
    """Yellow notice, hidden while there is nothing to warn about."""

    close_requested = Signal()

    def __init__(self, closable: bool = False) -> None:
        """Build the notice, hidden.

        Args:
            closable: Whether it has a button to close it.
        """
        super().__init__()
        self.setObjectName("leftOutNotice")
        self.setAccessibleName("Aviso de cores fora da conta")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(12)
        row.addWidget(make_label("ⓘ", "note-icon"), 0, Qt.AlignmentFlag.AlignTop)
        self.label = make_label("", None)
        self.label.setWordWrap(True)
        # The names come from the person: never read them as rich text.
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        self.label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroller = QScrollArea()
        self.scroller.setObjectName("leftOutScroll")
        self.scroller.setFrameShape(QFrame.Shape.NoFrame)
        self.scroller.setWidgetResizable(True)
        self.scroller.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroller.setWidget(self.label)
        row.addWidget(self.scroller, 1)
        self.close_button = make_button("×", "note-close")
        self.close_button.setAccessibleName("Fechar aviso")
        self.close_button.setToolTip("Fechar aviso")
        self.close_button.clicked.connect(self.close_requested)
        self.close_button.setVisible(closable)
        row.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignTop)
        self.hide()

    def show_text(self, text: str) -> None:
        """Show a warning.

        Args:
            text: The warning, or empty to hide the notice.
        """
        self.label.setText(text)
        self.setVisible(bool(text))
        self.fit()

    def fit(self) -> None:
        """Be as tall as the text, up to a few lines; more than that scrolls."""
        height = self.label.heightForWidth(self.scroller.viewport().width())
        self.scroller.setFixedHeight(min(max(height, 0), NOTICE_HEIGHT))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Follow the new width.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        self.fit()
