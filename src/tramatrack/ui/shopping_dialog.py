"""Window with the shopping list of some projects (RF45)."""

from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QSize, QStandardPaths, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.coverage import Purchase
from tramatrack.ui.color_step import SWATCH_PX, plural, swatch_icon
from tramatrack.ui.left_out_notice import LeftOutNotice
from tramatrack.ui.widgets import make_button, make_label

SIZE = QSize(520, 600)
FILE_NAME = "Lista de compras.txt"
FILE_FILTER = "Texto (*.txt)"
NO_PROJECTS = "Nenhum projeto aberto. Importe um gráfico para montar a lista."
NONE_CHECKED = "Marque pelo menos um projeto."
NOTHING_TO_BUY = "Nada falta comprar."
COPIED = "Lista copiada."
NOT_SAVED = "Não foi possível salvar a lista."

Count = Callable[[set[int]], tuple[list[Purchase], str]]
"""Gives what to buy for some projects, and the warning about left-out colors."""


def shopping_text(
    projects: Sequence[str], purchases: Sequence[Purchase], warning: str
) -> str:
    """Write the list as plain text, easy to read when pasted in a message.

    Args:
        projects: Names of the projects in the list.
        purchases: What to buy.
        warning: Warning about the colors left out, or empty.

    Returns:
        The text.
    """
    lines = ["Lista de compras de linhas", f"Projetos: {', '.join(projects)}", ""]
    lines += [f"- {item.thread.name}: {_skeins(item.skeins)}" for item in purchases]
    lines += ["", f"Total: {_skeins(sum(item.skeins for item in purchases))}"]
    if warning:
        lines += ["", f"Atenção: {warning}"]
    return "\n".join(lines) + "\n"


def _skeins(count: int) -> str:
    return plural(count, "meada", "meadas")


class ShoppingDialog(QDialog):
    """Projects to check, the skeins to buy of each color and how to take them."""

    def __init__(
        self,
        projects: Sequence[tuple[int, str]],
        checked: set[int],
        count: Count,
        save: Callable[[Path, str], None] | None = None,
        choose_target: Callable[[str], Path | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the window.

        Args:
            projects: Identifier and name of each open project.
            checked: Projects checked when the window opens.
            count: Gives the list and the warning for the checked projects.
            save: Saves the text to a file; raises OSError when it cannot.
                Without it there is no "Salvar como texto".
            choose_target: Asks where to save, given the suggested name, or
                returns None on cancel. Defaults to the system file dialog.
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Lista de compras")
        self.setModal(True)
        self.resize(SIZE)
        self._count = count
        self._save = save
        self._choose_target = choose_target or self._ask_target
        self._purchases: list[Purchase] = []
        self._warning = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(make_label("Lista de compras", "heading"))

        layout.addWidget(make_label("Projetos", "summary"))
        self.projects = QListWidget()
        self.projects.setAccessibleName("Projetos da lista")
        for identifier, name in projects:
            item = QListWidgetItem(name, self.projects)
            item.setData(Qt.ItemDataRole.UserRole, identifier)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(_state(identifier in checked))
        layout.addWidget(self.projects, 2)

        layout.addWidget(make_label("Comprar", "summary"))
        self.list = QListWidget()
        self.list.setAccessibleName("Meadas a comprar")
        self.list.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.list, 3)

        self.message = make_label("", "muted")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.total = make_label("", "summary")
        layout.addWidget(self.total)
        self.left_out = LeftOutNotice()
        layout.addWidget(self.left_out)
        layout.addStretch()
        self.status = make_label("", "muted")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.copy_button = make_button("Copiar", "primary")
        self.copy_button.clicked.connect(self._copy)
        buttons.addWidget(self.copy_button)
        self.save_button = make_button("Salvar como texto")
        self.save_button.clicked.connect(self._save_as)
        buttons.addWidget(self.save_button)
        self.save_button.setVisible(save is not None)
        buttons.addStretch(1)
        close = make_button("Fechar")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)

        self.projects.itemChanged.connect(self._show)
        self._show()

    def _checked(self) -> list[QListWidgetItem]:
        items = (self.projects.item(row) for row in range(self.projects.count()))
        return [item for item in items if item.checkState() == Qt.CheckState.Checked]

    def text(self) -> str:
        """Return the list as it is copied and saved."""
        names = [item.text() for item in self._checked()]
        return shopping_text(names, self._purchases, self._warning)

    def _show(self) -> None:
        ids = {int(item.data(Qt.ItemDataRole.UserRole)) for item in self._checked()}
        self._purchases, self._warning = self._count(ids) if ids else ([], "")
        self.list.clear()
        for item in self._purchases:
            text = f"{item.thread.name}: {_skeins(item.skeins)}"
            self.list.addItem(QListWidgetItem(swatch_icon(item.thread.rgb), text))
        found = bool(self._purchases)
        if not self.projects.count():
            message = NO_PROJECTS
        elif not ids:
            message = NONE_CHECKED
        else:
            message = "" if found else NOTHING_TO_BUY
        self.projects.setVisible(self.projects.count() > 0)
        self.message.setText(message)
        self.message.setVisible(bool(message))
        self.list.setVisible(found)
        total = sum(item.skeins for item in self._purchases)
        self.total.setText(f"Total: {_skeins(total)}")
        self.total.setVisible(found)
        self.left_out.show_text(self._warning)
        self.copy_button.setEnabled(found)
        self.save_button.setEnabled(found)
        # What was copied or saved is no longer what is shown.
        self.status.clear()

    def _copy(self) -> None:
        QGuiApplication.clipboard().setText(self.text())
        self.status.setText(COPIED)

    def _save_as(self) -> None:
        if self._save is None:
            return
        path = self._choose_target(FILE_NAME)
        if path is None:
            return
        try:
            self._save(path, self.text())
        except OSError:
            self.status.setText(NOT_SAVED)
            return
        self.status.setText(f"Lista salva em {path.name}.")

    def _ask_target(self, name: str) -> Path | None:
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        dialog = QFileDialog(self, "Salvar lista de compras", documents, FILE_FILTER)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("txt")
        dialog.selectFile(name)
        accepted = dialog.exec() == QFileDialog.DialogCode.Accepted
        names = dialog.selectedFiles() if accepted else []
        dialog.deleteLater()
        return Path(names[0]) if names else None


def _state(checked: bool) -> Qt.CheckState:
    return Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
