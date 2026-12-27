"""Windows that ask about the brands of thread (RF39, RF40)."""

from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.threads import ANCHOR, DMC
from tramatrack.ui.widgets import make_brand_button, make_label

BRAND_QUESTION = "Qual é a marca deste catálogo?"
REPLACES = "Se a marca já existir, o catálogo dela é substituído."
EMPTY_BRAND = "Digite o nome da marca."
EQUIVALENTS_QUESTION = "Mostrar equivalentes de qual marca?"
EQUIVALENTS_HINT = "Dá para mudar depois em Configurações."
EQUIVALENT_CHOICES = ((ANCHOR, ANCHOR), (DMC, DMC), ("", "Nenhuma"))
"""Brand of the equivalents, empty for none, and the text of its button."""


class BrandNameDialog(QDialog):
    """Ask the brand of a catalog file that does not say it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the dialog with an empty name.

        Args:
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Importar catálogo")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(make_label(BRAND_QUESTION, "summary"))
        self.field = QLineEdit()
        self.field.setAccessibleName(BRAND_QUESTION)
        layout.addWidget(self.field)
        self.error = make_label(EMPTY_BRAND, "error")
        self.error.setVisible(False)
        layout.addWidget(self.error)
        layout.addWidget(make_label(REPLACES, "muted"))
        buttons = QDialogButtonBox()
        buttons.addButton("Importar", QDialogButtonBox.ButtonRole.AcceptRole)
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


class EquivalentChooser(QWidget):
    """One button for each brand the equivalents may be of, and one for none."""

    def __init__(self) -> None:
        """Build the buttons."""
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.group = QButtonGroup(self)
        self.buttons: dict[str, QPushButton] = {}
        for brand, text in EQUIVALENT_CHOICES:
            button = make_brand_button(text)
            self.group.addButton(button)
            self.buttons[brand] = button
            row.addWidget(button)
        row.addStretch(1)

    @property
    def brand(self) -> str:
        """Brand chosen, or an empty text for none."""
        return next(
            brand for brand, button in self.buttons.items() if button.isChecked()
        )

    def show_choice(self, brand: str, main: str) -> None:
        """Mark a choice.

        Args:
            brand: Brand of the equivalents, or an empty text for none.
            main: The main brand, which cannot be its own equivalent.
        """
        for name, button in self.buttons.items():
            button.setVisible(name != main)
        self.buttons[brand].setChecked(True)


class EquivalentDialog(QDialog):
    """Ask the brand of the equivalents after the main brand changed."""

    def __init__(self, brand: str, main: str, parent: QWidget | None = None) -> None:
        """Build the dialog.

        Args:
            brand: Choice marked at first, empty for none. Closing the window
                keeps it.
            main: The main brand now.
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Equivalentes")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(make_label(EQUIVALENTS_QUESTION, "summary"))
        self.chooser = EquivalentChooser()
        self.chooser.show_choice(brand, main)
        layout.addWidget(self.chooser)
        layout.addWidget(make_label(EQUIVALENTS_HINT, "muted"))
        buttons = QDialogButtonBox()
        buttons.addButton("OK", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
