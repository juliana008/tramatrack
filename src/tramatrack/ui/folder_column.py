"""The "Pastas" column of the Projetos screen (RF02)."""

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QButtonGroup,
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.folders import FolderOverview
from tramatrack.ui.widgets import make_button, make_label

ALL_PROJECTS = "Todos os projetos"
NEW_FOLDER_HINT = "Enter cria · Esc cancela"
RENAME_HINT = "Enter salva · Esc cancela"


def _projects_text(count: int) -> str:
    return "1 projeto" if count == 1 else f"{count} projetos"


EMPTY_NAME = "Digite um nome."


class NameField(QLineEdit):
    """Text field that also reports the Esc key."""

    cancelled = Signal()
    """Emitted when the person presses Esc."""

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        """Emit cancelled on Esc; handle every other key as usual.

        Args:
            event: The key press.
        """
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class NameEditor(QWidget):
    """Field to type a folder name, with a hint and room for an error."""

    def __init__(self, accessible_name: str, hint: str, text: str = "") -> None:
        """Build the editor.

        Args:
            accessible_name: Name read by screen readers for the field.
            hint: Keys that save and cancel, shown under the field.
            text: Name the field starts with, all selected.
        """
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 6)
        layout.setSpacing(4)
        self.field = NameField(text)
        self.field.setProperty("role", "folder-field")
        self.field.setAccessibleName(accessible_name)
        self.field.selectAll()
        layout.addWidget(self.field)
        self.error = make_label("", "error")
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        layout.addWidget(make_label(hint, "hint"))

    def show_error(self, text: str) -> None:
        """Show a message under the field and keep it open.

        Args:
            text: Message for the person.
        """
        self.error.setText(text)
        self.error.show()
        self.field.setFocus()


class FolderColumn(QWidget):
    """List of folders with their project counts and the "+ Nova pasta" button.

    The first row, "Todos os projetos", stands for no filter. Picking a row
    marks it and emits folder_selected; the screen decides what to show.
    Each folder row has a "⋯" button, and a right-click, with "Renomear"
    and "Excluir pasta". The column only reports what the person asked for;
    a presenter calls the use cases and refreshes it.
    """

    folder_selected = Signal(object)
    """Emitted with the identifier of the picked folder, or None for all."""

    create_requested = Signal(str)
    """Emitted with the name typed for a new folder."""

    rename_requested = Signal(int, str)
    """Emitted with a folder identifier and the new name typed for it."""

    delete_requested = Signal(int)
    """Emitted with a folder identifier once the person confirms deleting."""

    def __init__(self) -> None:
        """Build the column with only "Todos os projetos"."""
        super().__init__()
        self.setFixedWidth(200)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(2)
        self._layout.addWidget(make_label("PASTAS", "section"))

        self._rows = QVBoxLayout()
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(2)
        self._layout.addLayout(self._rows)
        self.new_folder_button = make_button("+ Nova pasta", "folder-new")
        self.new_folder_button.clicked.connect(self.start_new_folder)
        self._layout.addWidget(self.new_folder_button)
        self._layout.addStretch(1)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self.buttons: dict[int | None, QPushButton] = {}
        self.more_buttons: dict[int, QPushButton] = {}
        self._names: dict[int, str] = {}
        self._selected: int | None = None
        self.editor: NameEditor | None = None
        self._renaming: int | None = None
        self.show_overview(FolderOverview(all_projects=0, folders=()))

    @property
    def selected(self) -> int | None:
        """Identifier of the marked folder, or None for "Todos os projetos"."""
        return self._selected

    @property
    def renaming(self) -> int | None:
        """Identifier of the folder whose name is being edited, or None."""
        return self._renaming

    def show_overview(self, overview: FolderOverview) -> None:
        """Show the folders and their counts, keeping the marked row.

        An open name editor is closed. If the marked folder is no longer in
        the list, "Todos os projetos" is marked and folder_selected is
        emitted with None.

        Args:
            overview: Folders in order, with their counts.
        """
        self.close_editor()
        for button in self.buttons.values():
            self._group.removeButton(button)
            self._rows.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons = {}
        self.more_buttons = {}
        self._names = {}
        self._add_row(None, ALL_PROJECTS, overview.all_projects)
        for item in overview.folders:
            self._add_row(item.folder.id, item.folder.name, item.projects)
        gone = self._selected not in self.buttons
        if gone:
            self._selected = None
        self.buttons[self._selected].setChecked(True)
        if gone:
            self.folder_selected.emit(None)

    def start_new_folder(self) -> None:
        """Swap "+ Nova pasta" for a field to type the name of the folder."""
        self.close_editor()
        editor = NameEditor("Nome da nova pasta", NEW_FOLDER_HINT)
        editor.field.returnPressed.connect(
            lambda: self.create_requested.emit(editor.field.text())
        )
        self._open_editor(editor, self._layout, self.new_folder_button)

    def start_rename(self, folder_id: int) -> None:
        """Swap a folder row for a field with its name, to rename it.

        Args:
            folder_id: Identifier of a folder shown in the column.
        """
        self.close_editor()
        editor = NameEditor("Novo nome da pasta", RENAME_HINT, self._names[folder_id])
        editor.field.returnPressed.connect(
            lambda: self.rename_requested.emit(folder_id, editor.field.text())
        )
        self._renaming = folder_id
        self._open_editor(editor, self._rows, self.buttons[folder_id])

    def show_error(self, text: str) -> None:
        """Show a message under the open name field.

        Args:
            text: Message for the person.
        """
        if self.editor is not None:
            self.editor.show_error(text)

    def close_editor(self) -> None:
        """Close the name field, if open, and show what it replaced."""
        if self.editor is None:
            return
        editor, self.editor = self.editor, None
        editor.hide()
        editor.deleteLater()
        if self._renaming is not None and self._renaming in self.buttons:
            self.buttons[self._renaming].show()
        self._renaming = None
        self.new_folder_button.show()

    def menu_for(self, folder_id: int) -> QMenu:
        """Build the menu of a folder, with "Renomear" and "Excluir pasta".

        Args:
            folder_id: Identifier of a folder shown in the column.

        Returns:
            The menu, not shown yet.
        """
        name = self._names[folder_id]
        menu = QMenu(self)
        menu.setAccessibleName(f"Mais ações: {name}")
        rename = menu.addAction("Renomear")
        rename.triggered.connect(lambda: self.start_rename(folder_id))
        menu.addSeparator()
        delete = menu.addAction("Excluir pasta")
        delete.triggered.connect(lambda: self._delete(folder_id))
        return menu

    def confirm_delete(self, name: str) -> bool:
        """Ask whether to delete a folder.

        Args:
            name: Name of the folder.

        Returns:
            True when the person chooses to delete it.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Excluir pasta")
        box.setText(f"Excluir a pasta “{name}”?")
        box.setInformativeText(
            "Os projetos dela não são apagados: ficam em Todos os projetos, sem pasta."
        )
        keep = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        delete = box.addButton("Excluir pasta", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is delete

    def _open_editor(
        self, editor: NameEditor, layout: QVBoxLayout, replaced: QWidget
    ) -> None:
        editor.field.cancelled.connect(self.close_editor)
        layout.insertWidget(layout.indexOf(replaced), editor)
        replaced.hide()
        self.editor = editor
        editor.field.setFocus()

    def _add_row(self, folder_id: int | None, name: str, count: int) -> None:
        button = make_button("", "folder")
        button.setCheckable(True)
        button.setAccessibleName(f"{name}, {_projects_text(count)}")
        row = QHBoxLayout(button)
        row.setContentsMargins(12, 0, 4 if folder_id is not None else 12, 0)
        row.setSpacing(6)
        name_label = make_label(name, "folder-name")
        count_label = make_label(str(count), "muted")
        for label in (name_label, count_label):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        row.addWidget(name_label, 1)
        row.addWidget(count_label)
        button.toggled.connect(lambda on: self._mark(name_label, on))
        button.clicked.connect(lambda: self._pick(folder_id))
        if folder_id is not None:
            self._names[folder_id] = name
            more = make_button("⋯", "folder-more")
            more.setAccessibleName(f"Mais ações: {name}")
            more.clicked.connect(lambda: self._open_menu(folder_id))
            row.addWidget(more)
            self.more_buttons[folder_id] = more
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            button.customContextMenuRequested.connect(
                lambda point: self._open_menu(folder_id, button.mapToGlobal(point))
            )
        self._group.addButton(button)
        self._rows.addWidget(button)
        self.buttons[folder_id] = button

    def _open_menu(self, folder_id: int, where: QPoint | None = None) -> None:
        if where is None:
            more = self.more_buttons[folder_id]
            where = more.mapToGlobal(QPoint(0, more.height()))
        menu = self.menu_for(folder_id)
        menu.exec(where)
        menu.deleteLater()

    def _delete(self, folder_id: int) -> None:
        if self.confirm_delete(self._names[folder_id]):
            self.delete_requested.emit(folder_id)

    def _mark(self, label: QWidget, on: bool) -> None:
        label.setProperty("current", on)
        label.style().unpolish(label)
        label.style().polish(label)

    def _pick(self, folder_id: int | None) -> None:
        self._selected = folder_id
        self.folder_selected.emit(folder_id)
