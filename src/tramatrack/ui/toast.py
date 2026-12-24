"""Notice at the bottom of the screen with an "Desfazer" button."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QWidget

from tramatrack.ui.widgets import make_button, make_label

VISIBLE_MS = 10_000
"""How long a notice stays on the screen."""


class Toast(QFrame):
    """Dark notice with a message, "Desfazer" and a close button.

    It floats over its parent, at the bottom and centered, and goes away after
    a few seconds, or before that when the person acts on it.
    """

    undo_requested = Signal()
    """Emitted when the person clicks "Desfazer"."""

    def __init__(self, parent: QWidget) -> None:
        """Build the toast, hidden.

        Args:
            parent: Widget the toast floats over.
        """
        super().__init__(parent)
        self.setObjectName("toast")
        self.setAccessibleName("Aviso")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 12, 14, 12)
        layout.setSpacing(16)
        self.message = make_label("", "toast-text")
        self.undo_button = make_button("Desfazer", "toast")
        self.close_button = make_button("×", "toast-close")
        self.close_button.setAccessibleName("Fechar aviso")
        layout.addWidget(self.message)
        layout.addWidget(self.undo_button)
        layout.addWidget(self.close_button)
        self.undo_button.clicked.connect(self.undo_requested)
        self.undo_button.clicked.connect(self.hide)
        self.close_button.clicked.connect(self.hide)
        self.expiry = QTimer(self)
        self.expiry.setSingleShot(True)
        self.expiry.setInterval(VISIBLE_MS)
        self.expiry.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, can_undo: bool = True) -> None:
        """Show a message, replacing the previous one.

        Args:
            text: Message for the person.
            can_undo: Whether to offer "Desfazer".
        """
        self.message.setText(text)
        self.undo_button.setVisible(can_undo)
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.expiry.start()

    def reposition(self) -> None:
        """Center the toast near the bottom of its parent."""
        parent = self.parentWidget()
        if parent is None:
            return
        x = (parent.width() - self.width()) // 2
        y = parent.height() - self.height() - 32
        self.move(max(x, 0), max(y, 0))
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop, True)
