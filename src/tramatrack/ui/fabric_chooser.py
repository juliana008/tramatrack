"""Choice of the fabric count and the strands of a project (RF55)."""

from PySide6.QtCore import Qt, Signal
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

from tramatrack.domain.fabric_setup import (
    COMMON_STRANDS,
    FABRIC_COUNTS,
    MAX_STRANDS,
    MIN_STRANDS,
    FabricSetup,
    InvalidFabricSetupError,
)
from tramatrack.ui.widgets import SegmentButton, make_label

DIALOG_TITLE = "Tecido e fios"
FABRIC_TITLE = "Tecido (pontos por polegada)"
STRANDS_TITLE = "Fios por ponto"
OTHER_STRANDS = "Outro"
FIRST_CUSTOM_STRANDS = 4
STRANDS_MESSAGE = f"Use de {MIN_STRANDS} a {MAX_STRANDS} fios."
SAVE_TEXT = "Salvar"
CANCEL_TEXT = "Cancelar"

_OTHER = 0
"""Identifier of the "Outro" button, never a number of strands."""


def strands_text(strands: int) -> str:
    """Write a number of strands.

    Args:
        strands: How many.

    Returns:
        For example "1 fio" or "2 fios".
    """
    return f"{strands} {'fio' if strands == 1 else 'fios'}"


class FabricChooser(QWidget):
    """Buttons for the Aida count and the strands of each stitch."""

    changed = Signal()
    """Emitted when the person changes a choice."""

    def __init__(
        self, fabric_title: str = FABRIC_TITLE, *, allow_other: bool = True
    ) -> None:
        """Build the two rows of buttons.

        Args:
            fabric_title: Text above the fabric buttons.
            allow_other: Whether "Outro" lets the person type the strands.
        """
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        layout.addWidget(make_label(fabric_title, "summary"))
        self._counts = QButtonGroup(self)
        self.count_buttons: dict[int, QPushButton] = {}
        row = self._row(layout)
        for count in FABRIC_COUNTS:
            button = self._choice(f"Aida {count}", self._counts, count, row)
            self.count_buttons[count] = button
        row.addStretch(1)

        layout.addWidget(make_label(STRANDS_TITLE, "summary"))
        self._strands = QButtonGroup(self)
        self.strand_buttons: dict[int, QPushButton] = {}
        row = self._row(layout)
        for strands in COMMON_STRANDS:
            button = self._choice(strands_text(strands), self._strands, strands, row)
            self.strand_buttons[strands] = button

        self.other_button: QPushButton | None = None
        self.other_field = QLineEdit()
        self.other_field.setAccessibleName("Número de fios")
        self.other_field.setFixedWidth(72)
        self.other_field.setMaxLength(3)
        self.other_field.setProperty("role", "strands")
        self.other_unit = make_label("fios")
        self.message = make_label(STRANDS_MESSAGE, "error")
        if allow_other:
            self.other_button = self._choice(OTHER_STRANDS, self._strands, _OTHER, row)
            row.addWidget(self.other_field)
            row.addWidget(self.other_unit)
            row.addWidget(self.message)
            self.other_field.textEdited.connect(self._changed)
        row.addStretch(1)
        self.set_setup(FabricSetup())

    def set_setup(self, setup: FabricSetup) -> None:
        """Mark a fabric and a number of strands.

        Args:
            setup: What to show as chosen. Strands without a button need
                "Outro".
        """
        self.count_buttons[setup.count].setChecked(True)
        button = self.strand_buttons.get(setup.strands)
        if button is None and self.other_button is not None:
            self.other_field.setText(str(setup.strands))
            button = self.other_button
        else:
            self.other_field.setText(str(FIRST_CUSTOM_STRANDS))
        if button is not None:
            button.setChecked(True)
        self._update()

    def setup(self) -> FabricSetup | None:
        """Return what is chosen, or None while the typed strands are wrong."""
        strands = self._strands.checkedId()
        if strands == _OTHER:
            text = self.other_field.text().strip()
            if not text.isdecimal():
                return None
            strands = int(text)
        try:
            return FabricSetup(self._counts.checkedId(), strands)
        except InvalidFabricSetupError:
            return None

    def _row(self, layout: QVBoxLayout) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        layout.addLayout(row)
        return row

    def _choice(
        self, text: str, group: QButtonGroup, identifier: int, row: QHBoxLayout
    ) -> QPushButton:
        button = SegmentButton(text)
        button.setProperty("role", "choice")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setCheckable(True)
        button.clicked.connect(self._changed)
        group.addButton(button, identifier)
        row.addWidget(button)
        return button

    def _update(self) -> None:
        other = self._strands.checkedId() == _OTHER
        self.other_field.setVisible(other)
        self.other_unit.setVisible(other)
        self.message.setVisible(other and self.setup() is None)

    def _changed(self) -> None:
        self._update()
        self.changed.emit()


class FabricDialog(QDialog):
    """Change the fabric and strands of a project that already exists."""

    def __init__(self, setup: FabricSetup, parent: QWidget | None = None) -> None:
        """Build the dialog with the current choice.

        Args:
            setup: Fabric and strands the project uses now.
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle(DIALOG_TITLE)
        self.setModal(True)
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addWidget(make_label(DIALOG_TITLE, "heading"))
        self.chooser = FabricChooser()
        self.chooser.set_setup(setup)
        layout.addWidget(self.chooser)
        buttons = QDialogButtonBox()
        self.save_button = buttons.addButton(
            SAVE_TEXT, QDialogButtonBox.ButtonRole.AcceptRole
        )
        buttons.addButton(CANCEL_TEXT, QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.chooser.changed.connect(self._update)
        self._update()

    def _update(self) -> None:
        self.save_button.setEnabled(self.chooser.setup() is not None)
