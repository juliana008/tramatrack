from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import ManageProjects
from tramatrack.application.settings import ManageSettings
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_settings_repository import (
    SqliteSettingsRepository,
)
from tramatrack.ui.fabric_chooser import FabricChooser, FabricDialog
from tramatrack.ui.main_window import MainWindow


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def settings(database: Database) -> ManageSettings:
    return ManageSettings(SqliteSettingsRepository(database))


@pytest.fixture
def projects(database: Database, tmp_path: Path) -> ManageProjects:
    return ManageProjects(
        SqliteProjectRepository(database),
        ProjectChartFiles(DataFolder(tmp_path / "data")),
        clock=lambda: datetime.now(UTC),
    )


@pytest.fixture
def window(
    qapp: QApplication,
    database: Database,
    projects: ManageProjects,
    settings: ManageSettings,
) -> MainWindow:
    folders = ManageFolders(
        SqliteFolderRepository(database), SqliteProjectRepository(database)
    )
    return MainWindow(projects, folders, settings=settings)


def test_outro_takes_from_1_to_12_strands(qapp: QApplication) -> None:
    chooser = FabricChooser()
    assert chooser.other_button is not None

    chooser.other_button.click()
    assert chooser.setup() == FabricSetup(14, 4)

    for typed in ("", "0", "13", "2,5"):
        chooser.other_field.setText(typed)
        chooser.other_field.textEdited.emit(typed)
        assert chooser.setup() is None
        assert not chooser.message.isHidden()
        assert chooser.message.text() == "Use de 1 a 12 fios."

    chooser.other_field.setText("12")
    chooser.other_field.textEdited.emit("12")
    assert chooser.setup() == FabricSetup(14, 12)
    assert chooser.message.isHidden()

    chooser.strand_buttons[3].click()
    assert chooser.setup() == FabricSetup(14, 3)
    assert chooser.other_field.isHidden()


def test_the_default_of_the_settings_is_saved_and_starts_the_import(
    window: MainWindow, settings: ManageSettings
) -> None:
    chooser = window.settings_page.fabric_chooser
    assert chooser.other_button is None

    chooser.count_buttons[18].click()
    chooser.strand_buttons[1].click()

    assert settings.default_fabric_setup() == FabricSetup(18, 1)
    window._show_details()
    assert window.import_wizard.fabric_chooser.setup() == FabricSetup(18, 1)


def test_the_project_is_not_created_with_wrong_strands(window: MainWindow) -> None:
    wizard = window.import_wizard
    wizard.show_project_details("Rosa", [(None, "Sem pasta")], None)
    wizard._show_step(wizard.pages.count() - 1)
    chooser = wizard.fabric_chooser
    assert chooser.other_button is not None
    assert wizard.next_button.isEnabled()

    chooser.other_button.click()
    chooser.other_field.setText("20")
    chooser.other_field.textEdited.emit("20")

    assert not wizard.next_button.isEnabled()


def test_tecido_e_fios_changes_a_project_and_can_be_undone(
    window: MainWindow,
    projects: ManageProjects,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = projects.create("Rosa")
    window._open_area(window._current)
    offered: list[FabricSetup | None] = []

    def choose(dialog: FabricDialog) -> int:
        offered.append(dialog.chooser.setup())
        dialog.chooser.count_buttons[16].click()
        return QDialog.DialogCode.Accepted.value

    monkeypatch.setattr(FabricDialog, "exec", choose)
    [card] = window.projects_page.cards
    menu = card.build_menu()
    [action] = [a for a in menu.actions() if a.text() == "Tecido e fios"]
    action.trigger()

    assert offered == [FabricSetup(14, 2)]
    [summary] = projects.list_projects()
    assert summary.project.fabric_setup == FabricSetup(16, 2)

    window.projects_page.toast.undo_requested.emit()

    [summary] = projects.list_projects()
    assert summary.project.id == project.id
    assert summary.project.fabric_setup is None
