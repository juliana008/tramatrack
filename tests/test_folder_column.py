from collections.abc import Iterator

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from tramatrack.application.folders import FolderCount, FolderOverview
from tramatrack.domain.folder import Folder
from tramatrack.ui.folder_column import FolderColumn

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

    column.show_overview(
        FolderOverview(all_projects=4, folders=(FolderCount(NATAL, 1),))
    )

    assert column.selected is None
    assert column.buttons[None].isChecked()


def test_new_folder_button_emits_a_request(column: FolderColumn) -> None:
    requests: list[bool] = []
    column.new_folder_requested.connect(lambda: requests.append(True))

    column.new_folder_button.click()

    assert column.new_folder_button.text() == "+ Nova pasta"
    assert requests == [True]
