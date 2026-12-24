from collections.abc import Iterator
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
from tramatrack.ui.screens import NEW_FOLDER_ITEM


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


def pick_new_folder(window: MainWindow) -> None:
    box = window.import_wizard.folder_box
    index = box.findText(NEW_FOLDER_ITEM)
    box.setCurrentIndex(index)
    box.activated.emit(index)


@pytest.mark.parametrize(
    ("typed", "chosen", "folders"),
    [
        ("Natal", "Natal", ["Presentes", "Natal"]),
        (" presentes ", "Presentes", ["Presentes"]),
        ("  ", "Sem pasta", ["Presentes"]),
        (None, "Sem pasta", ["Presentes"]),
    ],
)
def test_a_folder_can_be_created_in_the_last_import_step(
    qapp: QApplication,
    database: Database,
    tmp_path: Path,
    typed: str | None,
    chosen: str,
    folders: list[str],
) -> None:
    repository = SqliteProjectRepository(database)
    manage = ManageFolders(SqliteFolderRepository(database), repository)
    manage.create("Presentes")
    window = MainWindow(
        ManageProjects(repository, ProjectChartFiles(DataFolder(tmp_path))),
        manage,
        ask_folder_name=lambda: typed,
    )
    wizard = window.import_wizard
    wizard.show_project_details("Urso", [(None, "Sem pasta")], None)

    pick_new_folder(window)

    assert wizard.folder_box.currentText() == chosen
    assert wizard.project_name == "Urso"
    assert [count.folder.name for count in manage.overview().folders] == folders
