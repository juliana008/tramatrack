from collections.abc import Iterator

import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QMessageBox

from tramatrack.application.folders import FolderCount, FolderOverview
from tramatrack.domain.folder import Folder
from tramatrack.ui.folder_column import FolderColumn, NameEditor

NATAL = Folder(id=1, name="Natal", position=1)
PRESENTES = Folder(id=2, name="Presentes", position=2)
OVERVIEW = FolderOverview(
    all_projects=4,
    folders=(FolderCount(NATAL, 1), FolderCount(PRESENTES, 3)),
)


@pytest.fixture
def column(qapp: QApplication) -> Iterator[FolderColumn]:
    widget = FolderColumn()
    yield widget
    widget.deleteLater()


def texts(column: FolderColumn, folder_id: int | None) -> list[str]:
    button = column.buttons[folder_id]
    return [label.text() for label in button.findChildren(QLabel)]


def press(editor: NameEditor, key: Qt.Key) -> None:
    for kind in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease):
        event = QKeyEvent(kind, key, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(editor.field, event)


def trigger(column: FolderColumn, folder_id: int, text: str) -> None:
    menu = column.menu_for(folder_id)
    next(a for a in menu.actions() if a.text() == text).trigger()


def test_starts_with_all_projects_marked(column: FolderColumn) -> None:
    assert list(column.buttons) == [None]
    assert texts(column, None) == ["Todos os projetos", "0"]
    assert column.buttons[None].isChecked()
    assert column.selected is None


def test_shows_folders_in_order_with_counts(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)

    assert list(column.buttons) == [None, 1, 2]
    assert texts(column, None) == ["Todos os projetos", "4"]
    assert texts(column, 1) == ["Natal", "1"]
    assert texts(column, 2) == ["Presentes", "3"]
    assert column.buttons[1].accessibleName() == "Natal, 1 projeto"
    assert column.buttons[2].accessibleName() == "Presentes, 3 projetos"


def test_picking_a_folder_marks_it_and_emits_its_id(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    picked: list[int | None] = []
    column.folder_selected.connect(picked.append)

    column.buttons[2].click()
    column.buttons[None].click()

    assert picked == [2, None]
    assert column.selected is None
    assert column.buttons[None].isChecked()
    assert not column.buttons[2].isChecked()


def test_marked_folder_name_is_bold(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)

    column.buttons[1].click()
    name = column.buttons[1].findChildren(QLabel)[0]
    other = column.buttons[None].findChildren(QLabel)[0]

    assert name.property("current") is True
    assert other.property("current") is False


def test_new_counts_keep_the_marked_folder(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    column.buttons[1].click()
    old_rows = list(column.buttons.values())

    column.show_overview(
        FolderOverview(
            all_projects=4,
            folders=(FolderCount(NATAL, 2), FolderCount(PRESENTES, 2)),
        )
    )

    assert all(row.isHidden() for row in old_rows)
    assert column.selected == 1
    assert column.buttons[1].isChecked()
    assert texts(column, 1) == ["Natal", "2"]


def test_marked_folder_that_is_gone_falls_back_to_all(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    column.buttons[2].click()
    picked: list[int | None] = []
    column.folder_selected.connect(picked.append)

    column.show_overview(
        FolderOverview(all_projects=4, folders=(FolderCount(NATAL, 1),))
    )

    assert column.selected is None
    assert column.buttons[None].isChecked()
    assert picked == [None]


def test_new_folder_swaps_the_button_for_a_field(column: FolderColumn) -> None:
    column.new_folder_button.click()

    assert column.new_folder_button.text() == "+ Nova pasta"
    assert column.new_folder_button.isHidden()
    assert column.editor is not None
    assert column.editor.field.text() == ""
    assert column.editor.field.accessibleName() == "Nome da nova pasta"
    hint = column.editor.findChildren(QLabel)[-1]
    assert hint.text() == "Enter cria · Esc cancela"


def test_enter_asks_to_create_the_folder(column: FolderColumn) -> None:
    names: list[str] = []
    column.create_requested.connect(names.append)
    column.new_folder_button.click()
    assert column.editor is not None
    column.editor.field.setText("Páscoa")

    press(column.editor, Qt.Key.Key_Return)

    assert names == ["Páscoa"]
    assert column.editor is not None


def test_esc_cancels_the_new_folder(column: FolderColumn) -> None:
    names: list[str] = []
    column.create_requested.connect(names.append)
    column.new_folder_button.click()
    editor = column.editor
    assert editor is not None
    editor.field.setText("Páscoa")

    press(editor, Qt.Key.Key_Escape)

    assert names == []
    assert column.editor is None
    assert editor.isHidden()
    assert not column.new_folder_button.isHidden()


def test_other_keys_still_type_in_the_field(column: FolderColumn) -> None:
    column.new_folder_button.click()
    assert column.editor is not None

    QApplication.sendEvent(
        column.editor.field,
        QKeyEvent(
            QEvent.Type.KeyPress, Qt.Key.Key_A, Qt.KeyboardModifier.NoModifier, "a"
        ),
    )

    assert column.editor.field.text() == "a"


def test_show_error_keeps_the_field_open(column: FolderColumn) -> None:
    column.new_folder_button.click()
    assert column.editor is not None

    column.show_error("Já existe uma pasta com esse nome.")

    assert not column.editor.error.isHidden()
    assert column.editor.error.text() == "Já existe uma pasta com esse nome."


def test_show_error_without_a_field_does_nothing(column: FolderColumn) -> None:
    column.show_error("Já existe uma pasta com esse nome.")

    assert column.editor is None


def test_each_folder_has_a_more_button_and_a_right_click_menu(
    column: FolderColumn,
) -> None:
    column.show_overview(OVERVIEW)

    assert list(column.more_buttons) == [1, 2]
    assert column.more_buttons[1].text() == "⋯"
    assert column.more_buttons[1].accessibleName() == "Mais ações: Natal"
    policy = column.buttons[1].contextMenuPolicy()
    assert policy is Qt.ContextMenuPolicy.CustomContextMenu
    assert column.buttons[None].contextMenuPolicy() is not policy


def test_folder_menu_items(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)

    menu = column.menu_for(1)

    items = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert items == ["Renomear", "Excluir pasta"]
    assert menu.accessibleName() == "Mais ações: Natal"


@pytest.mark.parametrize("right_click", [False, True])
def test_more_button_and_right_click_open_the_menu(
    column: FolderColumn,
    qapp: QApplication,
    right_click: bool,
) -> None:
    column.show_overview(OVERVIEW)
    seen: list[str] = []

    def close_menu() -> None:
        menu = qapp.activePopupWidget()
        assert isinstance(menu, QMenu)
        seen.append(menu.accessibleName())
        menu.close()

    QTimer.singleShot(0, close_menu)
    if right_click:
        column.buttons[2].customContextMenuRequested.emit(
            column.buttons[2].rect().center()
        )
    else:
        column.more_buttons[2].click()

    assert seen == ["Mais ações: Presentes"]


def test_rename_swaps_the_row_for_a_field_with_its_name(
    column: FolderColumn,
) -> None:
    column.show_overview(OVERVIEW)

    trigger(column, 1, "Renomear")

    assert column.renaming == 1
    assert column.buttons[1].isHidden()
    assert column.editor is not None
    assert column.editor.field.text() == "Natal"
    assert column.editor.field.selectedText() == "Natal"
    assert column.editor.field.accessibleName() == "Novo nome da pasta"
    assert column.editor.findChildren(QLabel)[-1].text() == "Enter salva · Esc cancela"


def test_enter_asks_to_rename_and_esc_cancels(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    renames: list[tuple[int, str]] = []
    column.rename_requested.connect(lambda i, n: renames.append((i, n)))
    trigger(column, 2, "Renomear")
    assert column.editor is not None
    column.editor.field.setText("Aniversários")

    press(column.editor, Qt.Key.Key_Return)
    press(column.editor, Qt.Key.Key_Escape)

    assert renames == [(2, "Aniversários")]
    assert column.renaming is None
    assert not column.buttons[2].isHidden()


def test_opening_a_field_closes_the_other(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    trigger(column, 1, "Renomear")

    column.new_folder_button.click()

    assert column.renaming is None
    assert not column.buttons[1].isHidden()
    assert column.new_folder_button.isHidden()


def test_refresh_closes_the_field(column: FolderColumn) -> None:
    column.show_overview(OVERVIEW)
    trigger(column, 1, "Renomear")

    column.show_overview(OVERVIEW)

    assert column.editor is None
    assert column.renaming is None
    assert not column.buttons[1].isHidden()


@pytest.mark.parametrize("confirmed", [True, False])
def test_delete_asks_first(
    column: FolderColumn, monkeypatch: pytest.MonkeyPatch, confirmed: bool
) -> None:
    column.show_overview(OVERVIEW)
    asked: list[str] = []
    deleted: list[int] = []
    column.delete_requested.connect(deleted.append)

    def confirm(name: str) -> bool:
        asked.append(name)
        return confirmed

    monkeypatch.setattr(column, "confirm_delete", confirm)
    trigger(column, 1, "Excluir pasta")

    assert asked == ["Natal"]
    assert deleted == ([1] if confirmed else [])


@pytest.mark.parametrize(
    ("answer", "expected"), [("Excluir pasta", True), ("Cancelar", False)]
)
def test_confirm_delete_dialog(
    column: FolderColumn, qapp: QApplication, answer: str, expected: bool
) -> None:
    seen: list[tuple[str, str, str]] = []

    def click_answer() -> None:
        box = qapp.activeModalWidget()
        assert isinstance(box, QMessageBox)
        default = box.defaultButton()
        seen.append((box.text(), box.informativeText(), default.text()))
        next(b for b in box.buttons() if b.text() == answer).click()

    QTimer.singleShot(0, click_answer)

    assert column.confirm_delete("Natal") is expected
    assert seen == [
        (
            "Excluir a pasta “Natal”?",
            "Os projetos dela não são apagados: ficam em Todos os projetos, sem pasta.",
            "Cancelar",
        )
    ]
