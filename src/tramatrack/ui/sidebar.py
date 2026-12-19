"""Sidebar with the app's fixed areas."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QFrame, QPushButton, QVBoxLayout

from tramatrack.ui.screens import Screen
from tramatrack.ui.widgets import make_button, make_label

TOP_AREAS = (
    (Screen.PROJECTS, "Projetos"),
    (Screen.THREADS, "Linhas"),
    (Screen.TRASH, "Lixeira"),
)
BOTTOM_AREAS = (
    (Screen.SETTINGS, "Configurações"),
    (Screen.HELP, "Ajuda"),
)


class Sidebar(QFrame):
    """Navigation between Projetos, Linhas, Lixeira, Configurações and Ajuda."""

    area_selected = Signal(Screen)
    """Emitted with the area the person clicked."""

    def __init__(self) -> None:
        """Build the sidebar with one button per area."""
        super().__init__()
        self.setObjectName("sidebar")
        self.setAccessibleName("Áreas do app")
        self.setFixedWidth(208)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 24, 16, 24)
        layout.setSpacing(4)
        layout.addWidget(make_label("TramaTrack", "brand"))

        self.buttons: dict[Screen, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for screen, text in TOP_AREAS:
            layout.addWidget(self._add_button(screen, text, "nav"))
        layout.addStretch(1)
        for screen, text in BOTTOM_AREAS:
            layout.addWidget(self._add_button(screen, text, "nav-secondary"))

    def select(self, screen: Screen) -> None:
        """Mark an area as the current one without emitting a signal.

        Args:
            screen: Area to mark.
        """
        self.buttons[screen].setChecked(True)

    def _add_button(self, screen: Screen, text: str, role: str) -> QPushButton:
        button = make_button(text, role)
        button.setCheckable(True)
        button.clicked.connect(lambda: self.area_selected.emit(screen))
        self._group.addButton(button)
        self.buttons[screen] = button
        return button
