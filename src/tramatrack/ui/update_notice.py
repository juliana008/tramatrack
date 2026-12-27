"""Notice above the screens while there is a newer version of the app."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.widgets import make_button, make_label


class UpdateNotice(QWidget):
    """Yellow notice with "Atualizar", hidden while there is nothing to tell."""

    update_requested = Signal()
    """Emitted when the person clicks "Atualizar"."""

    def __init__(self) -> None:
        """Build the notice, hidden."""
        super().__init__()
        self._closed = False
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(40, 16, 40, 0)
        frame = QFrame()
        frame.setObjectName("updateNotice")
        frame.setAccessibleName("Aviso de versão nova")
        self._layout.addWidget(frame)
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(12)
        row.addWidget(make_label("ⓘ", "note-icon"))
        self.label = make_label("")
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        row.addWidget(self.label, 1)
        self.update_button = make_button("Atualizar", "note")
        self.update_button.clicked.connect(self.update_requested)
        row.addWidget(self.update_button)
        self.close_button = make_button("×", "note-close")
        self.close_button.setAccessibleName("Fechar aviso")
        self.close_button.setToolTip("Fechar aviso")
        self.close_button.clicked.connect(self._close)
        row.addWidget(self.close_button)
        self.hide()

    def show_text(self, text: str, can_update: bool) -> None:
        """Show a message, unless the person closed the notice.

        Args:
            text: The message.
            can_update: Whether to offer "Atualizar".
        """
        self.label.setText(text)
        self.update_button.setVisible(can_update)
        self.setVisible(not self._closed)

    def _close(self) -> None:
        self._closed = True
        self.hide()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Follow the margins of the screens.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        side = 20 if self.width() < NARROW_PAGE else 40
        self._layout.setContentsMargins(side, 16, side, 0)
