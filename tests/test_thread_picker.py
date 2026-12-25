"""Choosing the thread of a color (RF20), with invented threads."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.charts import ChangeChartThread, OpenChart
from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import ManageProjects
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.color_step import COL_LINE, NOTE_ROLE, ColorStep
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.thread_picker import NO_CATALOG, ThreadPicker

RED = (200, 30, 40)
WHITE = (255, 255, 255)
SNOW = Thread("Anchor", "00901", (250, 250, 250))
BRICK = Thread("Anchor", "00902", (190, 40, 50))
NAVY = Thread("Anchor", "00046", (20, 30, 90))


def _search(text: str) -> list[Thread]:
    return [thread for thread in (BRICK, NAVY, SNOW) if text in thread.name]


def _click(picker: ThreadPicker, row: int) -> None:
    item = picker.list.item(row)
    center = picker.list.visualItemRect(item).center()
    QTest.mouseClick(picker.list.viewport(), Qt.MouseButton.LeftButton, pos=center)


def test_lists_the_nearest_first_and_searches_by_code(qapp: QApplication) -> None:
    picker = ThreadPicker(_search, current=NAVY)

    assert picker.list.item(0).text() == "Anchor 00902"
    assert picker.list.currentItem().text() == "Anchor 00046"

    picker.search_field.setText("901")

    assert [picker.list.item(i).text() for i in range(picker.list.count())] == [
        "Anchor 00901"
    ]


def test_picking_answers_once(qapp: QApplication) -> None:
    picker = ThreadPicker(_search)
    picked: list[object] = []
    picker.chosen.connect(picked.append)
    picker.show()

    _click(picker, 1)
    picker.list.itemActivated.emit(picker.list.item(1))

    assert picked == [NAVY]


def test_no_thread_can_be_picked(qapp: QApplication) -> None:
    picker = ThreadPicker(_search, current=NAVY)
    picked: list[object] = []
    picker.chosen.connect(picked.append)

    picker.none_button.click()

    assert picked == [None]


def test_without_a_catalog_it_says_where_to_import(qapp: QApplication) -> None:
    picker = ThreadPicker(lambda _: [])

    assert picker.message.text() == NO_CATALOG
    assert picker.list.isHidden() and picker.search_field.isHidden()


def test_the_suggestion_is_written_under_the_thread(qapp: QApplication) -> None:
    step = ColorStep()
    colors = ColorList.of(ChartColors((WHITE, RED), ((0, 1),))).with_threads(
        [SNOW, BRICK]
    )
    asked: list[int] = []
    step.line_requested.connect(asked.append)
    step.show_colors(colors, Sensitivity(5))
    step.resize(1100, 600)
    step.show()

    item = step.table.item(1, COL_LINE)
    assert item is not None
    assert (item.text(), item.data(NOTE_ROLE)) == ("Anchor 00902", "sugestão")
    step.grab()
    step.table.cellClicked.emit(1, COL_LINE)
    step.keep_colors(colors.set_thread(1, SNOW))

    assert asked == [1]
    assert (item.text(), item.data(NOTE_ROLE)) == ("Anchor 00901", "")


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


def test_the_thread_is_changed_on_the_project_screen(
    qapp: QApplication, database: Database, tmp_path: Path
) -> None:
    repository = SqliteProjectRepository(database)
    charts = SqliteChartRepository(database)
    threads = SqliteThreadRepository(database)
    threads.replace_brands([SNOW, BRICK])
    project = repository.add("Rosa", datetime(2026, 1, 1, tzinfo=UTC))
    grid = Grid(2, 1, (0, 0), (2, 0), (2, 1), (0, 1))
    charts.save(
        project.id,
        StitchChart(grid, (ChartColor("Cor 1", RED, "a"),), ((0, 0),)),
    )
    files = ProjectChartFiles(DataFolder(tmp_path / "data"))
    window = MainWindow(
        ManageProjects(repository, files),
        ManageFolders(SqliteFolderRepository(database), repository),
        chart_opener=OpenChart(charts),
        thread_catalog=ManageThreadCatalog(PdfThreadCatalogReader(), threads),
        thread_changer=ChangeChartThread(charts),
    )
    window._open_project(project.id)
    cards = window.project_page.color_cards
    card = cards.cards[0]
    assert card.line_button.isHidden()

    card.click()
    assert not card.line_button.isHidden()
    card.line_button.click()
    picker = window.thread_picker
    assert picker is not None
    assert picker.list.item(0).text() == "Anchor 00902"
    _click(picker, 0)

    saved = charts.load(project.id)
    assert saved is not None
    assert saved.colors[0].code == "00902"
    assert card.title_label.text() == "Anchor 00902"
    assert cards.active == 0
    window.close()
