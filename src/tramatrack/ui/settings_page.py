"""The "Configurações" screen: for now, only the "Backup" card (RF49)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QWidget

from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

BACKUP_TEXT = (
    "Guarde uma cópia dos seus projetos em um arquivo .zip, "
    "ou traga de volta um backup."
)

COPYRIGHT_WARNING = (
    "O backup inclui o arquivo original do gráfico. "
    "Guarde para você; não compartilhe gráficos de outras pessoas."
)


class SettingsPage(QWidget):
    """Cards of settings, two in a row.

    The page only reports what the person asked for; a presenter calls the
    use cases.
    """

    export_requested = Signal()
    """Emitted when the person asks to export every project."""

    import_requested = Signal()
    """Emitted when the person asks to import a backup."""

    def __init__(self) -> None:
        """Build the page."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(22)
        self.heading = make_label("Configurações", "heading")
        layout.addWidget(self.heading)

        self.export_button = make_button("Exportar tudo")
        self.export_button.clicked.connect(self.export_requested)
        self.import_button = make_button("Importar backup")
        self.import_button.clicked.connect(self.import_requested)

        cards = QGridLayout()
        cards.setSpacing(20)
        cards.setColumnStretch(0, 1)
        cards.setColumnStretch(1, 1)
        cards.addWidget(self._build_backup_card(), 0, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(cards)
        layout.addStretch(1)
        self.toast = Toast(self)

    def _build_backup_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("settingsCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        layout.addWidget(make_label("Backup", "settings-title"))
        for text, role in ((BACKUP_TEXT, None), (COPYRIGHT_WARNING, "muted")):
            label = make_label(text, role)
            label.setWordWrap(True)
            layout.addWidget(label)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.import_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return card

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the notice at the bottom.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        self.toast.reposition()
