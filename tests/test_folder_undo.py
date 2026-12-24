from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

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

NOW = datetime(2026, 12, 24, tzinfo=UTC)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def folders(database: Database) -> ManageFolders:
    return ManageFolders(
        SqliteFolderRepository(database), SqliteProjectRepository(database)
    )


def folder_of(database: Database, project_id: int) -> str | None:
    project = SqliteProjectRepository(database).get(project_id)
    assert project is not None
    if project.folder_id is None:
        return None
    folder = SqliteFolderRepository(database).get(project.folder_id)
    assert folder is not None
    return folder.name


def test_restoring_a_folder_brings_back_its_projects(
    database: Database, folders: ManageFolders
) -> None:
    projects = SqliteProjectRepository(database)
    natal = folders.create("Natal")
    folders.create("Presentes")
    kept = projects.add("Urso", NOW)
    trashed = projects.add("Sino", NOW)
    for project in (kept, trashed):
        folders.move_project(project.id, natal.id)
    projects.move_to_trash(trashed.id, NOW)

    folders.restore(folders.delete(natal.id))

    names = [item.folder.name for item in folders.overview().folders]
    assert names == ["Natal", "Presentes"]
    assert folder_of(database, kept.id) == "Natal"
    assert folder_of(database, trashed.id) == "Natal"


def test_restoring_leaves_a_project_moved_since(
    database: Database, folders: ManageFolders
) -> None:
    projects = SqliteProjectRepository(database)
    natal = folders.create("Natal")
    other = folders.create("Presentes")
    project = projects.add("Urso", NOW)
    folders.move_project(project.id, natal.id)
    deleted = folders.delete(natal.id)
    folders.move_project(project.id, other.id)
    folders.create("natal")

    folders.restore(deleted)

    assert folder_of(database, project.id) == "Presentes"
    assert len(folders.overview().folders) == 2


def test_deleting_a_folder_offers_to_undo(
    qapp: QApplication, database: Database, folders: ManageFolders, tmp_path: Path
) -> None:
    projects = ManageProjects(
        SqliteProjectRepository(database), ProjectChartFiles(DataFolder(tmp_path))
    )
    natal = folders.create("Natal")
    project = projects.create("Urso")
    folders.move_project(project.id, natal.id)
    window = MainWindow(projects, folders)
    page = window.projects_page

    page.column.delete_requested.emit(natal.id)

    assert page.toast.message.text() == "Pasta “Natal” excluída."
    assert folder_of(database, project.id) is None

    page.toast.undo_button.click()

    assert folder_of(database, project.id) == "Natal"
    assert [item.folder.name for item in folders.overview().folders] == ["Natal"]
