"""The "?" button that lists the shortcuts of a screen."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from tramatrack.ui.widgets import make_label

Shortcuts = Sequence[tuple[str, str]]
"""What each shortcut does and the keys or mouse gesture for it."""

EMBROIDER_SHORTCUTS = (
    ("Marcar ou desmarcar um ponto", "Clique ou Espaço"),
    ("Escolher o ponto pelo teclado", "Tab até o gráfico, depois setas"),
    ("Marcar vários pontos seguidos", "Arrastar"),
    ("Marcar uma área", "Shift + arrastar"),
    ("Desmarcar uma área", "Ctrl + Shift + arrastar"),
    ("Zoom", "Rodinha do mouse, + ou −"),
    ("Mover o gráfico", "Arrastar com o botão direito, ou setas"),
    ("Próximo ponto que falta", "P"),
    ("Ver o gráfico inteiro", "0"),
    ("Cancelar a área; fora disso, todas as cores", "Esc"),
    ("Desfazer / refazer", "Ctrl + Z / Ctrl + Y"),
    ("Andar entre botões e campos", "Tab / Shift + Tab"),
)
"""Shortcuts of the embroider screen, also listed in "Ajuda"."""

WIDTH = 520
"""Width of the pop-up list."""


def add_shortcut_rows(layout: QVBoxLayout, shortcuts: Shortcuts) -> None:
    """Add one line for each shortcut, what it does beside its keys.

    Args:
        layout: Where to add the lines.
        shortcuts: The shortcuts to list.
    """
    for what, keys in shortcuts:
        row = QHBoxLayout()
        row.setSpacing(16)
        label = make_label(what)
        label.setWordWrap(True)
        row.addWidget(label, 1)
        keys_label = make_label(keys, "summary")
        keys_label.setWordWrap(True)
        keys_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        row.addWidget(keys_label, 1)
        layout.addLayout(row)


class ShortcutsPopup(QFrame):
    """A pop-up list of shortcuts, closed by Esc or a click outside."""

    def __init__(
        self, title: str, shortcuts: Shortcuts, parent: QWidget | None = None
    ) -> None:
        """Build the list.

        Args:
            title: Heading of the list.
            shortcuts: The shortcuts to list.
            parent: Widget the list belongs to.
        """
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("shortcutsPopup")
        self.setAccessibleName(title)
        self.setAccessibleDescription(
            ". ".join(f"{what}: {keys}" for what, keys in shortcuts)
        )
        self.setFixedWidth(WIDTH)
        column = QVBoxLayout(self)
        column.setContentsMargins(18, 14, 18, 14)
        column.setSpacing(10)
        column.addWidget(make_label(title, "summary"))
        add_shortcut_rows(column, shortcuts)

    def popup_below(self, anchor: QWidget) -> None:
        """Show the list just below a widget, aligned to its right side.

        It stays inside the screen.

        Args:
            anchor: The widget that was clicked.
        """
        self.adjustSize()
        corner = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 6))
        x = corner.x() - self.width()
        screen = anchor.screen().availableGeometry()
        self.move(max(screen.left(), x), corner.y())
        self.show()


class ShortcutsButton(QPushButton):
    """A discreet "?" that opens the list of shortcuts of a screen."""

    def __init__(self, title: str, shortcuts: Shortcuts) -> None:
        """Build the button.

        Args:
            title: Heading of the list.
            shortcuts: The shortcuts to list.
        """
        super().__init__("?")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("role", "icon")
        self.setFixedSize(44, 40)
        self.setAccessibleName("Atalhos")
        self.setToolTip("Ver os atalhos")
        # Enter in a dialog must keep pressing its own default button.
        self.setAutoDefault(False)
        self.popup = ShortcutsPopup(title, shortcuts, self)
        self.clicked.connect(lambda: self.popup.popup_below(self))
