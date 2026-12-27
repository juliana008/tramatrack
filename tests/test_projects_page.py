from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import ManageProjects
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.project_card import ProjectCard, describe_last_access
from tramatrack.ui.screens import Screen


class Services:
    def __init__(self, tmp_path: Path, database: Database) -> None:
        repository = SqliteProjectRepository(database)
        self.projects = ManageProjects(
            repository, ProjectChartFiles(DataFolder(tmp_path))
        )
        self.folders = ManageFolders(SqliteFolderRepository(database), repository)


@pytest.fixture
def services(tmp_path: Path) -> Iterator[Services]:
    with Database.open(tmp_path / "t.db") as database:
        yield Services(tmp_path, database)


def make_window(services: Services) -> MainWindow:
    return MainWindow(services.projects, services.folders)


def names(window: MainWindow) -> list[str]:
    return [card.name_label.text() for card in window.projects_page.cards]


def card(window: MainWindow, name: str) -> ProjectCard:
    return next(c for c in window.projects_page.cards if c.project_name == name)


def menu_texts(project_card: ProjectCard, view: str = "main") -> list[str]:
    return [a.text() for a in project_card.build_menu(view).actions() if a.text()]


def test_empty_state_stays_without_projects(qapp: QApplication, services: Services):
    window = make_window(services)
    page = window.projects_page

    assert page.views.currentWidget() is page.empty_state
    assert page.column.isHidden()


def test_lists_cards_by_last_access(qapp: QApplication, services: Services) -> None:
    first = services.projects.create("Primeiro")
    services.projects.create("Segundo")
    services.projects.open(first.id)

    window = make_window(services)

    assert names(window) == ["Primeiro", "Segundo"]
    first_card = window.projects_page.cards[0]
    assert first_card.percent_label.text() == "0% concluído"
    assert first_card.when_label.text() == "aberto hoje"
    assert first_card.more_button.accessibleName() == "Mais ações: Primeiro"
    assert menu_texts(first_card) == [
        "Renomear",
        "Duplicar",
        "Mover para pasta ›",
        "Tecido e fios",
        "Meadas gastas",
        "Adicionar fotos",
        "Pausar",
        "Exportar backup",
    ]
    trash = first_card.build_menu().actions()[-1].defaultWidget()
    assert trash.text() == "Mover para a lixeira"


def test_click_opens_project_and_records_access(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Antigo")
    services.projects.create("Novo")
    window = make_window(services)

    QTest.mouseClick(card(window, "Antigo"), Qt.MouseButton.LeftButton)

    assert window.current_screen is Screen.PROJECT
    assert names(window) == ["Antigo", "Novo"]


def test_rename_with_undo(qapp: QApplication, services: Services) -> None:
    services.projects.create("Um")
    window = make_window(services)
    page = window.projects_page

    page.cards[0].start_rename()
    editor = page.cards[0].editor
    assert editor is not None
    editor.field.setText("   ")
    editor.field.returnPressed.emit()
    assert names(window) == ["Um"]
    assert page.cards[0].editor is not None

    editor.field.setText("Dois")
    editor.field.returnPressed.emit()
    assert names(window) == ["Dois"]
    assert page.toast.message.text() == "Renomeado para “Dois”."

    page.toast.undo_button.click()
    assert names(window) == ["Um"]


def test_rename_escape_cancels(qapp: QApplication, services: Services) -> None:
    services.projects.create("Um")
    window = make_window(services)
    project_card = window.projects_page.cards[0]

    project_card.start_rename()
    assert project_card.editor is not None
    QTest.keyClick(project_card.editor.field, Qt.Key.Key_Escape)

    assert project_card.editor is None
    assert names(window) == ["Um"]


def test_duplicate_goes_on_top_and_undo_removes_it(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Velho")
    services.projects.create("Novo")
    window = make_window(services)
    window.projects_page.ask_keep_progress = lambda name: False  # type: ignore[method-assign]

    window.projects_page.duplicate_requested.emit(card(window, "Velho").project_id)

    assert names(window) == ["Velho (cópia)", "Novo", "Velho"]
    window.projects_page.toast.undo_button.click()
    assert names(window) == ["Novo", "Velho"]


def test_opening_the_copy_drops_the_undo_of_duplicate(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Velho")
    services.projects.create("Novo")
    window = make_window(services)
    page = window.projects_page
    page.ask_keep_progress = lambda name: False  # type: ignore[method-assign]
    page.duplicate_requested.emit(card(window, "Velho").project_id)

    page.open_requested.emit(card(window, "Novo").project_id)
    assert not page.toast.isHidden()

    QTest.mouseClick(card(window, "Velho (cópia)"), Qt.MouseButton.LeftButton)
    assert page.toast.isHidden()
    page.toast.undo_requested.emit()

    assert "Velho (cópia)" in names(window)


@pytest.mark.parametrize(
    ("answer", "expected", "notice"),
    [
        (True, ["Velho (cópia)", "Velho"], "com o progresso"),
        (False, ["Velho (cópia)", "Velho"], "sem o progresso"),
        (None, ["Velho"], ""),
    ],
)
def test_duplicate_follows_the_answer(
    qapp: QApplication,
    services: Services,
    answer: bool | None,
    expected: list[str],
    notice: str,
) -> None:
    services.projects.create("Velho")
    window = make_window(services)
    page = window.projects_page
    asked: list[str] = []

    def ask(name: str) -> bool | None:
        asked.append(name)
        return answer

    page.ask_keep_progress = ask  # type: ignore[method-assign]

    page.duplicate_requested.emit(card(window, "Velho").project_id)

    assert asked == ["Velho"]
    assert names(window) == expected
    assert notice in page.toast.message.text()


def test_trash_and_undo(qapp: QApplication, services: Services) -> None:
    services.projects.create("Some")
    window = make_window(services)
    page = window.projects_page

    page.trash_requested.emit(page.cards[0].project_id)
    assert names(window) == []
    assert page.toast.message.text() == "“Some” foi para a lixeira."
    assert page.views.currentWidget() is page.empty_state

    page.toast.undo_button.click()
    assert names(window) == ["Some"]


def test_move_updates_counts_filters_and_undoes(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Item")
    natal = services.folders.create("Natal")
    window = make_window(services)
    page = window.projects_page
    assert menu_texts(page.cards[0], "move") == [
        "‹ Mover para pasta",
        "Sem pasta",
        "Natal",
    ]

    page.move_requested.emit(page.cards[0].project_id, natal.id)

    assert page.toast.message.text() == "“Item” foi para Natal."
    assert page.column.buttons[natal.id].accessibleName() == "Natal, 1 projeto"
    page.column.buttons[natal.id].click()
    assert names(window) == ["Item"]
    checked = [a.isChecked() for a in page.cards[0].build_menu("move").actions()[2:]]
    assert checked == [False, True]

    page.toast.undo_button.click()
    assert page.column.buttons[natal.id].accessibleName() == "Natal, 0 projetos"
    assert page.views.currentWidget() is page.nothing_here


def test_stale_action_just_refreshes(qapp: QApplication, services: Services) -> None:
    window = make_window(services)
    window.projects_page.trash_requested.emit(999)
    window.projects_page.rename_requested.emit(999, "x")
    assert names(window) == []


@pytest.mark.parametrize(
    ("opened", "days", "text"),
    [
        (True, 0, "aberto hoje"),
        (True, 1, "aberto ontem"),
        (True, 5, "há 5 dias"),
        (False, 0, "criado hoje"),
        (False, 1, "criado ontem"),
        (False, 3, "criado há 3 dias"),
    ],
)
def test_describe_last_access(opened: bool, days: int, text: str) -> None:
    now = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
    assert describe_last_access(opened, now - timedelta(days=days), now) == text


def test_toast_close_button_hides_it(qapp: QApplication, services: Services) -> None:
    services.projects.create("A")
    window = make_window(services)
    page = window.projects_page
    page.trash_requested.emit(page.cards[0].project_id)
    page.toast.show_message("x")
    assert not page.toast.isHidden()
    assert page.toast.close_button.accessibleName() == "Fechar aviso"

    page.toast.close_button.click()

    assert page.toast.isHidden()
    assert all(isinstance(label, QLabel) for label in page.toast.findChildren(QLabel))


def test_trash_menu_button_trashes_the_project(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Lixo")
    window = make_window(services)
    project_card = window.projects_page.cards[0]
    menu = project_card.build_menu()
    button = menu.actions()[-1].defaultWidget()
    assert button.property("role") == "menu-danger"

    button.click()

    assert names(window) == []


def test_search_ignores_case_and_accents_and_matches_the_folder(
    qapp: QApplication, services: Services
) -> None:
    services.projects.create("Crânio")
    gift = services.projects.create("Presente")
    natal = services.folders.create("Natal")
    services.folders.move_project(gift.id, natal.id)
    window = make_window(services)
    page = window.projects_page

    page.search_field.setText("CRANIO")
    assert names(window) == ["Crânio"]

    page.search_field.setText("natal")
    assert names(window) == ["Presente"]

    page.search_field.setText("zzz")
    assert page.views.currentWidget() is page.nothing_found

    page.clear_filters_button.click()
    assert page.search_field.text() == ""
    assert sorted(names(window)) == ["Crânio", "Presente"]


def test_pause_resume_and_status_filter(qapp: QApplication, services: Services) -> None:
    services.projects.create("Item")
    services.projects.create("Outro")
    window = make_window(services)
    page = window.projects_page
    item = card(window, "Item")
    assert "Pausar" in menu_texts(item)

    page.pause_requested.emit(item.project_id)

    assert page.toast.message.text() == "“Item” ficou pausado."
    assert "Retomar" in menu_texts(card(window, "Item"))
    page.status_filter.setCurrentIndex(2)
    assert names(window) == ["Item"]
    page.status_filter.setCurrentIndex(1)
    assert names(window) == ["Outro"]

    page.status_filter.setCurrentIndex(0)
    page.toast.undo_button.click()
    assert "Pausar" in menu_texts(card(window, "Item"))
    page.status_filter.setCurrentIndex(3)
    assert page.views.currentWidget() is page.nothing_found


def test_filters_apply_within_the_selected_folder(
    qapp: QApplication, services: Services
) -> None:
    inside = services.projects.create("Rato")
    services.projects.create("Rato fora")
    natal = services.folders.create("Natal")
    services.folders.move_project(inside.id, natal.id)
    window = make_window(services)
    page = window.projects_page

    page.column.buttons[natal.id].click()
    page.search_field.setText("rato")

    assert names(window) == ["Rato"]
