from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog

from tramatrack.application.projects import ManageProjects
from tramatrack.domain.project import DesignerCredit
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.credit_dialog import CreditDialog
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import ProjectPage, Screen, credit_line


def test_credit_line_joins_what_is_informed() -> None:
    assert credit_line(DesignerCredit("Ana", "Loja X")) == (
        "Designer: Ana · Fonte: Loja X"
    )
    assert credit_line(DesignerCredit(source="Livro")) == "Fonte: Livro"
    assert credit_line(DesignerCredit()) == ""


def test_project_page_shows_the_credit_only_when_informed(qapp: QApplication) -> None:
    page = ProjectPage()

    page.show_project("Enfeite", DesignerCredit("Ana"))
    assert page.title_label.text() == "Enfeite"
    assert not page.credit_label.isHidden()
    assert page.credit_label.text() == "Designer: Ana"

    page.show_project("Enfeite", DesignerCredit())
    assert page.credit_label.isHidden()


def test_dialog_starts_with_the_credit_and_returns_what_was_typed(
    qapp: QApplication,
) -> None:
    dialog = CreditDialog(DesignerCredit("Ana", "Loja X"))
    assert dialog.name_field.text() == "Ana"

    dialog.name_field.setText("Bia")
    dialog.source_field.setText("")

    assert dialog.credit() == DesignerCredit("Bia", "")


@pytest.fixture
def projects(tmp_path: Path) -> Iterator[ManageProjects]:
    folder = DataFolder(tmp_path)
    with Database.open(folder.database_path) as database:
        yield ManageProjects(
            SqliteProjectRepository(database), ProjectChartFiles(folder)
        )


def test_window_saves_the_credit_and_shows_it(
    qapp: QApplication, projects: ManageProjects, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = projects.create("Enfeite")
    window = MainWindow(projects=projects)
    monkeypatch.setattr(CreditDialog, "exec", lambda self: QDialog.DialogCode.Accepted)
    monkeypatch.setattr(
        CreditDialog, "credit", lambda self: DesignerCredit(" Ana ", "Loja X")
    )

    window._open_project(project.id)  # noqa: SLF001
    assert window.current_screen is Screen.PROJECT
    assert window.project_page.credit_label.isHidden()
    window.project_page.credit_button.click()

    assert window.project_page.credit_label.text() == "Designer: Ana · Fonte: Loja X"
    assert projects.list_projects()[0].project.designer.name == "Ana"
    window.deleteLater()
