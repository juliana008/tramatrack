"""Window that asks the name of a folder created during the import."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from tramatrack.ui.folder_column import EMPTY_NAME
from tramatrack.ui.widgets import make_label


class FolderNameDialog(QDialog):
    """A name field that stays open, with a message, while it is empty."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the dialog with an empty name.

        Args:
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Nova pasta")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(make_label("Nome da pasta:"))
        self.field = QLineEdit()
        self.field.setAccessibleName("Nome da pasta")
        layout.addWidget(self.field)
        self.error = make_label(EMPTY_NAME, "error")
        self.error.setVisible(False)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox()
        buttons.addButton("OK", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def name(self) -> str:
        """Name as typed."""
        return self.field.text()

    def accept(self) -> None:
        """Close only with a name; without one, ask for it."""
        if not self.name.strip():
            self.error.setVisible(True)
            self.field.setFocus()
            return
        super().accept()
