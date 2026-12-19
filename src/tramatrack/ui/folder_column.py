"""The "Pastas" column of the Projetos screen (RF02)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.folders import FolderOverview
from tramatrack.ui.screens import make_button, make_label

ALL_PROJECTS = "Todos os projetos"


def _projects_text(count: int) -> str:
    return "1 projeto" if count == 1 else f"{count} projetos"


class FolderColumn(QWidget):
    """List of folders with their project counts and the "+ Nova pasta" button.

    The first row, "Todos os projetos", stands for no filter. Picking a row
    marks it and emits folder_selected; the screen decides what to show.
    """

    folder_selected = Signal(object)
    """Emitted with the identifier of the picked folder, or None for all."""

    new_folder_requested = Signal()
    """Emitted when the person clicks "+ Nova pasta"."""

    def __init__(self) -> None:
        """Build the column with only "Todos os projetos"."""
        super().__init__()
        self.setFixedWidth(200)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addWidget(make_label("PASTAS", "section"))

        self._rows = QVBoxLayout()
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(2)
        layout.addLayout(self._rows)
        self.new_folder_button = make_button("+ Nova pasta", "folder-new")
        self.new_folder_button.clicked.connect(self.new_folder_requested)
        layout.addWidget(self.new_folder_button)
        layout.addStretch(1)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[int | None, QPushButton] = {}
        self._selected: int | None = None
        self.show_overview(FolderOverview(all_projects=0, folders=()))

    @property
    def selected(self) -> int | None:
        """Identifier of the marked folder, or None for "Todos os projetos"."""
        return self._selected

    def show_overview(self, overview: FolderOverview) -> None:
        """Show the folders and their counts, keeping the marked row.

        If the marked folder is no longer in the list, "Todos os projetos" is
        marked instead, without emitting folder_selected.

        Args:
            overview: Folders in order, with their counts.
        """
        for button in self.buttons.values():
            self._group.removeButton(button)
            self._rows.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons = {}
        self._add_row(None, ALL_PROJECTS, overview.all_projects)
        for item in overview.folders:
            self._add_row(item.folder.id, item.folder.name, item.projects)
        if self._selected not in self.buttons:
            self._selected = None
        self.buttons[self._selected].setChecked(True)

    def _add_row(self, folder_id: int | None, name: str, count: int) -> None:
        button = make_button("", "folder")
        button.setCheckable(True)
        button.setAccessibleName(f"{name}, {_projects_text(count)}")
        row = QHBoxLayout(button)
        row.setContentsMargins(12, 0, 12, 0)
        name_label = make_label(name, "folder-name")
        count_label = make_label(str(count), "muted")
        for label in (name_label, count_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(name_label, 1)
        row.addWidget(count_label)
        button.toggled.connect(lambda on: self._mark(name_label, on))
        button.clicked.connect(lambda: self._pick(folder_id))
        self._group.addButton(button)
        self._rows.addWidget(button)
        self.buttons[folder_id] = button

    def _mark(self, label: QWidget, on: bool) -> None:
        label.setProperty("current", on)
        label.style().unpolish(label)
        label.style().polish(label)

    def _pick(self, folder_id: int | None) -> None:
        self._selected = folder_id
        self.folder_selected.emit(folder_id)
