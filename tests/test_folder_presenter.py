from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from tramatrack.application.folders import ManageFolders
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.folder_column import FolderColumn
from tramatrack.ui.folder_presenter import FolderPresenter

CREATED = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def projects(database: Database) -> SqliteProjectRepository:
    return SqliteProjectRepository(database)


@pytest.fixture
def folders(database: Database, projects: SqliteProjectRepository) -> ManageFolders:
    return ManageFolders(SqliteFolderRepository(database), projects)


@pytest.fixture
def column(qapp: QApplication) -> Iterator[FolderColumn]:
    widget = FolderColumn()
    yield widget
    widget.deleteLater()


def rows(column: FolderColumn) -> list[list[str]]:
    return [
        [label.text() for label in button.findChildren(QLabel)]
        for button in column.buttons.values()
    ]


def test_shows_the_saved_folders(
    column: FolderColumn,
    folders: ManageFolders,
    projects: SqliteProjectRepository,
) -> None:
    natal = folders.create("Natal")
    folders.move_project(projects.add("Ursinho", CREATED).id, natal.id)
    projects.add("Rato", CREATED)

    _presenter = FolderPresenter(column, folders)

    assert rows(column) == [["Todos os projetos", "2"], ["Natal", "1"]]


def test_creates_a_folder_at_the_end(
    column: FolderColumn, folders: ManageFolders
) -> None:
    folders.create("Natal")
    _presenter = FolderPresenter(column, folders)

    column.start_new_folder()
    column.create_requested.emit("  Páscoa ")

    assert rows(column)[1:] == [["Natal", "0"], ["Páscoa", "0"]]
    assert column.editor is None


def test_empty_name_keeps_the_field_open_and_asks_for_one(
    column: FolderColumn, folders: ManageFolders
) -> None:
    _presenter = FolderPresenter(column, folders)
    column.start_new_folder()

    column.create_requested.emit("   ")

    assert column.editor is not None
    assert column.editor.error.text() == "Digite um nome."
    assert folders.overview().folders == ()


def test_taken_name_shows_a_message(
    column: FolderColumn, folders: ManageFolders
) -> None:
    folders.create("Natal")
    _presenter = FolderPresenter(column, folders)
    column.start_new_folder()

    column.create_requested.emit("natal")

    assert column.editor is not None
    assert column.editor.error.text() == "Já existe uma pasta com esse nome."
    assert len(folders.overview().folders) == 1


def test_renames_a_folder(column: FolderColumn, folders: ManageFolders) -> None:
    natal = folders.create("Natal")
    _presenter = FolderPresenter(column, folders)
    column.start_rename(natal.id)

    column.rename_requested.emit(natal.id, "Natal 2026")

    assert rows(column)[1:] == [["Natal 2026", "0"]]
    assert column.renaming is None


@pytest.mark.parametrize(
    ("name", "error"),
    [(" ", "Digite um nome."), ("PRESENTES", "Já existe uma pasta com esse nome.")],
)
def test_refused_rename_keeps_the_field_open(
    column: FolderColumn, folders: ManageFolders, name: str, error: str
) -> None:
    natal = folders.create("Natal")
    folders.create("Presentes")
    _presenter = FolderPresenter(column, folders)
    column.start_rename(natal.id)

    column.rename_requested.emit(natal.id, name)

    assert column.renaming == natal.id
    assert column.editor is not None
    assert column.editor.error.text() == error
    assert [f.folder.name for f in folders.overview().folders] == [
        "Natal",
        "Presentes",
    ]


def test_deleting_a_folder_keeps_its_projects(
    column: FolderColumn,
    folders: ManageFolders,
    projects: SqliteProjectRepository,
) -> None:
    natal = folders.create("Natal")
    folders.move_project(projects.add("Ursinho", CREATED).id, natal.id)
    _presenter = FolderPresenter(column, folders)
    column.buttons[natal.id].click()
    picked: list[int | None] = []
    column.folder_selected.connect(picked.append)

    column.delete_requested.emit(natal.id)

    assert rows(column) == [["Todos os projetos", "1"]]
    assert column.selected is None
    assert picked == [None]
