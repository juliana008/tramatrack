"""Sidebar with the app's fixed areas."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from tramatrack.ui.icons import ICON_SIZE, nav_icon
from tramatrack.ui.logo import MARK_SVG, logo_pixmap
from tramatrack.ui.screens import Screen
from tramatrack.ui.widgets import make_button, make_label

LOGO_PX = 28

TOP_AREAS = (
    (Screen.PROJECTS, "Projetos"),
    (Screen.GALLERY, "Galeria"),
    (Screen.THREADS, "Linhas"),
    (Screen.TRASH, "Lixeira"),
)
BOTTOM_AREAS = (
    (Screen.SETTINGS, "Configurações"),
    (Screen.HELP, "Ajuda"),
)


class Sidebar(QFrame):
    """Navigation between the fixed areas, from Projetos to Ajuda."""

    area_selected = Signal(Screen)
    """Emitted with the area the person clicked."""

    def __init__(self) -> None:
        """Build the sidebar with one button per area."""
        super().__init__()
        self.setObjectName("sidebar")
        self.setAccessibleName("Áreas do app")
        self.setFixedWidth(216)
        self._narrow = False
        self._scale = 1.0

        layout = self._layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 24, 16, 24)
        layout.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(2, 0, 0, 20)
        brand.setSpacing(6)
        self.logo = QLabel()
        self.logo.setObjectName("logo")
        self.logo.setPixmap(logo_pixmap(MARK_SVG, LOGO_PX, ratio=2))
        brand.addWidget(self.logo)
        brand.addWidget(make_label("TramaTrack", "brand"), 1)
        layout.addLayout(brand)

        self.buttons: dict[Screen, QPushButton] = {}
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        for screen, text in TOP_AREAS:
            layout.addWidget(self._add_button(screen, text, "nav"))
        layout.addStretch(1)
        for screen, text in BOTTOM_AREAS:
            layout.addWidget(self._add_button(screen, text, "nav-secondary"))

    def set_narrow(self, narrow: bool) -> None:
        """Take less width in a small window.

        Args:
            narrow: Whether the window is small.
        """
        self._narrow = narrow
        self._fit()

    def set_text_scale(self, scale: float) -> None:
        """Make room for larger text.

        Args:
            scale: 1 for the normal text size.
        """
        self._scale = scale
        self._fit()

    def _fit(self) -> None:
        extra = round((self._scale - 1) * 80)
        self.setFixedWidth((200 if self._narrow else 216) + extra)
        side = 8 if self._narrow else 16
        self._layout.setContentsMargins(side, 24, side, 24)

    def select(self, screen: Screen) -> None:
        """Mark an area as the current one without emitting a signal.

        Args:
            screen: Area to mark.
        """
        self.buttons[screen].setChecked(True)

    def _add_button(self, screen: Screen, text: str, role: str) -> QPushButton:
        button = make_button(text, role)
        button.setIcon(nav_icon(screen, muted=role == "nav-secondary"))
        button.setIconSize(ICON_SIZE)
        button.setCheckable(True)
        button.clicked.connect(lambda: self.area_selected.emit(screen))
        self._group.addButton(button)
        self.buttons[screen] = button
        return button
