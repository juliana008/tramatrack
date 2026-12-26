"""Small panel with a grid of symbols to give to a color (RF19)."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFrame, QGridLayout, QToolButton, QWidget

from tramatrack.domain.symbols import CHOOSABLE_SYMBOLS

COLUMNS = 8
BUTTON_PX = 40
SYMBOL_FONT = QFont()
SYMBOL_FONT.setFamilies(["Segoe UI Symbol", "DejaVu Sans", "Noto Sans Symbols2"])
SYMBOL_FONT.setPixelSize(20)


class SymbolPicker(QFrame):
    """A pop-up grid of symbols. Those used by other colors are dimmed."""

    chosen = Signal(str)
    """Emitted with the symbol the person picked."""

    def __init__(
        self, current: str, taken: frozenset[str], parent: QWidget | None = None
    ) -> None:
        """Build the grid.

        Args:
            current: Symbol the color has now, shown as checked.
            taken: Symbols of other colors, which cannot be picked.
            parent: Widget the panel belongs to.
        """
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("symbolPicker")
        self.setAccessibleName("Escolher símbolo")
        self.setStyleSheet(
            "#symbolPicker { background: #FBF8F3; border: 1px solid #C9BBA4; }"
            " QToolButton { border: 1px solid transparent; border-radius: 6px;"
            " background: transparent; color: #2E2A26; }"
            " QToolButton:hover:enabled { background: #F6F1E9; border-color: #C9BBA4; }"
            " QToolButton:checked { background: #EEF3EE; border-color: #4F6B58; }"
            " QToolButton:disabled { color: #CFC6B8; }"
        )
        grid = QGridLayout(self)
        grid.setContentsMargins(10, 10, 10, 10)
        grid.setSpacing(4)
        self.buttons: dict[str, QToolButton] = {}
        for position, symbol in enumerate(CHOOSABLE_SYMBOLS):
            button = QToolButton()
            button.setText(symbol)
            button.setFont(SYMBOL_FONT)
            button.setFixedSize(BUTTON_PX, BUTTON_PX)
            button.setCheckable(True)
            button.setChecked(symbol == current)
            button.setEnabled(symbol not in taken)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setAccessibleName(
                f"Símbolo {symbol}" + (" (em uso)" if symbol in taken else "")
            )
            button.clicked.connect(lambda _=False, s=symbol: self._pick(s))
            grid.addWidget(button, position // COLUMNS, position % COLUMNS)
            self.buttons[symbol] = button

    def popup_at(self, point: QPoint) -> None:
        """Show the panel with its top left corner at a screen point.

        Args:
            point: Position on the screen.
        """
        self.move(point)
        self.show()
        start = next((b for b in self.buttons.values() if b.isChecked()), None)
        if start is not None:
            start.setFocus()

    def _pick(self, symbol: str) -> None:
        self.chosen.emit(symbol)
        self.close()
