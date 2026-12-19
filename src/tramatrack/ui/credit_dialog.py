"""Dialog "Dados do gráfico" to enter the designer credit (RNF04)."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.project import DesignerCredit
from tramatrack.ui.widgets import make_label

SAVE_TEXT = "Salvar"
CANCEL_TEXT = "Cancelar"


class CreditDialog(QDialog):
    """Two optional fields: who designed the chart and where it came from."""

    def __init__(self, credit: DesignerCredit, parent: QWidget | None = None) -> None:
        """Build the dialog filled with the current credit.

        Args:
            credit: Credit already saved for the project.
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Dados do gráfico")
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(make_label("Dados do gráfico", "heading"))
        layout.addWidget(make_label("Designer (opcional)"))
        self.name_field = QLineEdit(credit.name)
        self.name_field.setAccessibleName("Designer")
        layout.addWidget(self.name_field)
        layout.addWidget(make_label("Fonte: loja, site ou livro (opcional)"))
        self.source_field = QLineEdit(credit.source)
        self.source_field.setAccessibleName("Fonte")
        layout.addWidget(self.source_field)
        buttons = QDialogButtonBox()
        buttons.addButton(SAVE_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(CANCEL_TEXT, QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def credit(self) -> DesignerCredit:
        """Return what the person typed, as it is in the fields."""
        return DesignerCredit(self.name_field.text(), self.source_field.text())
