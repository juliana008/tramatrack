"""Small window to link a color to a thread of the catalog (RF20)."""

from collections.abc import Callable, Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import SWATCH_PX, swatch_icon
from tramatrack.ui.widgets import make_button, make_label

SIZE = QSize(360, 480)
NO_CATALOG = "Importe o catálogo na tela “Linhas” para escolher uma linha."
NO_MATCH = "Nenhuma linha com esse código."


class ThreadPicker(QDialog):
    """The threads of the catalog, the most alike first, with a search."""

    chosen = Signal(object)
    """Emitted with the Thread picked, or None for "Sem linha"."""

    def __init__(
        self,
        search: Callable[[str], Sequence[Thread]],
        current: Thread | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the window.

        Args:
            search: Gives the threads that match a text, the nearest to the
                color first. All of them for an empty text.
            current: Thread the color has now, shown as selected.
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Trocar linha")
        self.resize(SIZE)
        self._search = search
        self._current = current
        self._done = False
        self._found: list[Thread] = []
        every = search("")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        self.search_field = QLineEdit()
        self.search_field.setProperty("role", "search")
        self.search_field.setPlaceholderText("Buscar pelo código")
        self.search_field.setAccessibleName("Buscar linha pelo código")
        self.search_field.setClearButtonEnabled(True)
        self.search_field.textChanged.connect(self._show)
        layout.addWidget(self.search_field)

        self.list = QListWidget()
        self.list.setAccessibleName("Linhas, as mais parecidas primeiro")
        self.list.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        self.list.setUniformItemSizes(True)
        self.list.itemClicked.connect(self._pick)
        self.list.itemActivated.connect(self._pick)
        layout.addWidget(self.list, 1)

        self.message = make_label(NO_MATCH if every else NO_CATALOG, "muted")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)

        buttons = QHBoxLayout()
        self.none_button = make_button("Sem linha")
        self.none_button.clicked.connect(lambda _=False: self._choose(None))
        cancel = make_button("Cancelar")
        cancel.clicked.connect(self.reject)
        # Enter in the search must not press a button.
        for button in (self.none_button, cancel):
            button.setAutoDefault(False)
        buttons.addWidget(self.none_button)
        buttons.addStretch(1)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)

        self._show("")
        if not every:
            self.search_field.hide()
            self.list.hide()
            layout.addStretch(1)

    def _show(self, text: str) -> None:
        self._found = list(self._search(text))
        self.list.clear()
        for thread in self._found:
            item = QListWidgetItem(swatch_icon(thread.rgb), thread.name)
            self.list.addItem(item)
            if thread == self._current:
                self.list.setCurrentItem(item)
        self.list.scrollToTop()
        self.message.setVisible(not self._found)

    def _pick(self, item: QListWidgetItem) -> None:
        self._choose(self._found[self.list.row(item)])

    def _choose(self, thread: Thread | None) -> None:
        # A double click also activates the item: answer only once.
        if self._done:
            return
        self._done = True
        self.chosen.emit(thread)
        self.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        """Keep Enter in the search from doing anything else.

        Args:
            event: The key event.
        """
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            event.accept()
            return
        super().keyPressEvent(event)
