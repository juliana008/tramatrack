from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import (
    ManageProjects,
    ProjectNotInTrashError,
)
from tramatrack.domain.project import days_in_trash, trash_expired
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.trash_page import TrashPage, deadline_text, deleted_text

START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class LockedFiles(ProjectChartFiles):
    def remove(self, project_id: int) -> None:
        raise OSError("file in use")


@dataclass
class App:
    folder: DataFolder
    repository: SqliteProjectRepository
    projects: ManageProjects
    folders: ManageFolders
    clock: Clock

    def add(self, name: str) -> int:
        project = self.projects.create(name)
        chart = self.folder.project_chart_dir(project.id) / "page.bin"
        chart.write_bytes(b"synthetic chart")
        return project.id


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    folder = DataFolder(tmp_path)
    clock = Clock()
    with Database.open(folder.database_path) as database:
        repository = SqliteProjectRepository(database)
        yield App(
            folder,
            repository,
            ManageProjects(repository, ProjectChartFiles(folder), clock),
            ManageFolders(SqliteFolderRepository(database), repository),
            clock,
        )


def test_a_project_expires_after_thirty_full_days() -> None:
    almost = START + timedelta(days=30, seconds=-1)

    assert not trash_expired(START, almost)
    assert trash_expired(START, START + timedelta(days=30))
    assert days_in_trash(START, almost) == 29
    assert days_in_trash(START, START - timedelta(hours=1)) == 0


def test_texts_of_the_rows() -> None:
    assert [deleted_text(n) for n in (0, 1, 3)] == ["hoje", "há 1 dia", "há 3 dias"]
    assert [deadline_text(n) for n in (1, 27)] == ["amanhã", "em 27 dias"]


def test_trash_lists_the_last_deleted_first(app: App) -> None:
    first, second, _kept = app.add("a"), app.add("b"), app.add("c")
    app.projects.delete(first)
    app.clock.now += timedelta(days=2)
    app.projects.delete(second)
    app.clock.now += timedelta(days=1)

    items = app.projects.list_trash()

    assert [(i.project.id, i.days_in_trash, i.days_left) for i in items] == [
        (second, 1, 29),
        (first, 3, 27),
    ]


def test_purge_deletes_only_expired_projects_and_their_files(app: App) -> None:
    old, recent, kept = app.add("old"), app.add("recent"), app.add("kept")
    app.projects.delete(old)
    app.clock.now += timedelta(days=1)
    app.projects.delete(recent)
    app.clock.now += timedelta(days=29)

    assert app.projects.purge_expired() == 0

    assert app.repository.get(old) is None
    assert not app.folder.project_chart_path(old).exists()
    for project_id in (recent, kept):
        assert app.repository.get(project_id) is not None
        assert app.folder.project_chart_path(project_id).is_dir()


def test_a_project_outside_the_trash_is_never_deleted_forever(app: App) -> None:
    project_id = app.add("kept")

    with pytest.raises(ProjectNotInTrashError):
        app.projects.delete_forever(project_id)

    assert app.folder.project_chart_path(project_id).is_dir()


def test_a_project_stays_when_its_files_cannot_be_removed(app: App) -> None:
    project_id = app.add("locked")
    app.projects.delete(project_id)
    locked = ManageProjects(app.repository, LockedFiles(app.folder), app.clock)

    assert locked.empty_trash() == 1

    assert app.repository.get(project_id) is not None


def test_empty_trash_keeps_the_other_projects(app: App) -> None:
    gone, kept = app.add("gone"), app.add("kept")
    app.projects.delete(gone)

    app.projects.empty_trash()

    assert app.repository.get(gone) is None
    assert app.repository.get(kept) is not None
    assert app.folder.project_chart_path(kept).is_dir()


@pytest.fixture
def window(qapp: QApplication, app: App) -> Iterator[MainWindow]:
    main_window = MainWindow(app.projects, app.folders)
    yield main_window
    main_window.deleteLater()


def open_trash(window: MainWindow) -> None:
    window.sidebar.buttons[Screen.TRASH].click()


def test_restore_and_undo_keep_the_deletion_date(app: App, window: MainWindow) -> None:
    project_id = app.add("Rato")
    folder = app.folders.create("Natal")
    app.folders.move_project(project_id, folder.id)
    app.projects.delete(project_id)
    app.clock.now += timedelta(days=28)
    open_trash(window)
    page = window.trash_page
    row = page.rows[project_id]
    assert row.meta_label.text() == "Projeto · pasta Natal · 0% concluído"
    assert row.deadline_label.text() == "em 2 dias"
    assert row.deadline_label.property("role") == "soon"

    row.restore_button.click()

    assert page.rows == {}
    assert page.toast.message.text() == "“Rato” voltou para Projetos."
    saved = app.repository.get(project_id)
    assert saved is not None and not saved.in_trash
    assert saved.folder_id == folder.id

    page.toast.undo_button.click()

    saved = app.repository.get(project_id)
    assert saved is not None and saved.trashed_at == START
    assert list(page.rows) == [project_id]


def test_delete_now_waits_for_confirmation(
    app: App, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = app.add("Rato")
    app.projects.delete(project_id)
    open_trash(window)
    page = window.trash_page
    monkeypatch.setattr(page, "confirm_delete", lambda name, photos: False)

    page.rows[project_id].delete_button.click()

    assert app.repository.get(project_id) is not None

    monkeypatch.setattr(page, "confirm_delete", lambda name, photos: True)
    page.rows[project_id].delete_button.click()

    assert app.repository.get(project_id) is None
    assert page.toast.message.text() == "“Rato” foi apagado para sempre."
    assert page.toast.undo_button.isHidden()
    assert not page.nothing.isHidden()


def test_emptying_waits_for_confirmation(
    app: App, window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = [app.add("a"), app.add("b")]
    for project_id in ids:
        app.projects.delete(project_id)
    open_trash(window)
    page = window.trash_page
    monkeypatch.setattr(page, "confirm_empty", lambda count, photos: False)

    page.empty_button.click()

    assert len(app.projects.list_trash()) == 2

    monkeypatch.setattr(page, "confirm_empty", lambda count, photos: True)
    page.empty_button.click()

    assert app.projects.list_trash() == []
    assert page.toast.message.text() == "Lixeira esvaziada."
    assert page.empty_button.isHidden()


@pytest.mark.parametrize("confirmed", [True, False])
@pytest.mark.parametrize(
    ("ask", "title", "text", "action"),
    [
        (
            lambda page: page.confirm_delete("Rato"),
            "Apagar “Rato” para sempre?",
            "O projeto, o progresso e o histórico serão apagados deste "
            "computador. Isso não pode ser desfeito.",
            "Apagar para sempre",
        ),
        (
            lambda page: page.confirm_empty(1),
            "Esvaziar a lixeira?",
            "O item será apagado deste computador para sempre. "
            "Isso não pode ser desfeito.",
            "Esvaziar lixeira",
        ),
        (
            lambda page: page.confirm_empty(3),
            "Esvaziar a lixeira?",
            "Os 3 itens serão apagados deste computador para sempre. "
            "Isso não pode ser desfeito.",
            "Esvaziar lixeira",
        ),
    ],
)
def test_trash_dialogs_keep_by_default(
    window: MainWindow,
    qapp: QApplication,
    ask: Callable[[TrashPage], bool],
    title: str,
    text: str,
    action: str,
    confirmed: bool,
) -> None:
    seen: list[tuple[str, str, str]] = []

    def click_answer() -> None:
        box = qapp.activeModalWidget()
        assert isinstance(box, QMessageBox)
        default = box.defaultButton()
        seen.append((box.text(), box.informativeText(), default.text()))
        answer = action if confirmed else "Cancelar"
        next(b for b in box.buttons() if b.text() == answer).click()

    QTimer.singleShot(0, click_answer)

    assert ask(window.trash_page) is confirmed
    assert seen == [(title, text, "Cancelar")]


def test_back_to_projects_shows_the_restored_project(
    app: App, window: MainWindow
) -> None:
    project_id = app.add("Rato")
    app.projects.delete(project_id)
    open_trash(window)
    window.trash_page.rows[project_id].restore_button.click()

    window.trash_page.back_button.click()

    assert window.current_screen is Screen.PROJECTS
    assert [card.project_id for card in window.projects_page.cards] == [project_id]
