"""Whether the stash covers the projects (RF44), with invented threads."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication

from tramatrack.application.settings import ManageSettings
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.coverage import colors_left_out, skeins_to_buy
from tramatrack.domain.grid import Grid
from tramatrack.domain.skeins_needed import ColorLeft, colors_left
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_settings_repository import (
    SqliteSettingsRepository,
)
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.left_out_notice import LeftOutNotice
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.responsive import MINIMUM_WINDOW
from tramatrack.ui.screens import Screen
from tramatrack.ui.threads_page import COL_NUMBER, COL_STATUS, COL_THREAD, ThreadsPage
from tramatrack.ui.threads_presenter import left_out_text

RED = Thread("Anchor", "00901", (180, 40, 40))
BLUE = Thread("Anchor", "00902", (40, 40, 180))


@pytest.mark.parametrize(
    ("needed", "stock", "to_buy"),
    [
        (0, Stock(), 0),
        (2, Stock(), 2),
        (2, Stock(1, 2), 1),
        (2, Stock(1, 3), 1),
        (2, Stock(2), 0),
        (1, Stock(0, 3), 1),
        (1, Stock(5), 0),
    ],
)
def test_a_started_skein_counts_as_its_fraction(
    needed: int, stock: Stock, to_buy: int
) -> None:
    assert skeins_to_buy(needed, stock) == to_buy


def _color(
    name: str, brand: str = "", code: str = "", *, fabric: bool = False
) -> ChartColor:
    return ChartColor(name, (1, 2, 3), name, brand, code, fabric)


def _chart(colors: tuple[ChartColor, ...], rows: int = 1) -> StitchChart:
    """Return a chart whose rows have one cell of each color."""
    cols = len(colors)
    grid = Grid(cols, rows, (0, 0), (cols, 0), (cols, rows), (0, rows))
    return StitchChart(grid, colors, (tuple(range(cols)),) * rows)


MIXED = (
    _color("Tecido", fabric=True),
    _color("Vermelho", "Anchor", "901"),
    _color("Verde"),
    _color("Preto", "DMC", "310"),
    _color("Roxo", "Anchor", "999"),
)


def test_colors_without_a_thread_of_the_catalog_are_left_out() -> None:
    colors = colors_left(_chart(MIXED))

    assert colors_left_out(colors, [RED]) == ("Verde", "Preto", "Roxo")
    assert colors_left(_chart(MIXED), [(0, 2)])[1] == ColorLeft("Preto", ("dmc", "310"))


def test_the_warning_names_the_colors_of_each_project() -> None:
    assert left_out_text([("A", ())]) == ""
    assert left_out_text([("A", ("Verde",)), ("B", ())]) == (
        "1 cor sem linha de um catálogo não entra na conta: A (Verde)"
    )
    assert left_out_text([("A", ("Verde", "Preto")), ("B", ("Azul",))]) == (
        "3 cores sem linha de um catálogo não entram na conta: "
        "A (Verde, Preto); B (Azul)"
    )


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


def _add(database: Database, name: str, chart: StitchChart) -> int:
    project = SqliteProjectRepository(database).add(name, datetime.now(UTC))
    SqliteChartRepository(database).save(project.id, chart)
    return project.id


def _window(database: Database) -> MainWindow:
    threads = SqliteThreadRepository(database)
    threads.replace_brands([RED, BLUE])
    settings = ManageSettings(SqliteSettingsRepository(database))
    return MainWindow(
        settings=settings,
        thread_catalog=ManageThreadCatalog(PdfThreadCatalogReader(), threads),
        stash=ManageStash(SqliteStashRepository(database)),
        skein_counter=CountSkeinsNeeded(
            SqliteProjectRepository(database),
            SqliteChartRepository(database),
            SqliteProgressRepository(database),
            settings.default_fabric_setup,
        ),
    )


def _red_project(database: Database, name: str) -> int:
    """Add a project that asks for 2 skeins of red."""
    color = _color("r", "Anchor", "901")
    grid = Grid(100, 20, (0, 0), (100, 0), (100, 20), (0, 20))
    return _add(database, name, StitchChart(grid, (color,), ((0,) * 100,) * 20))


def _rows(page: ThreadsPage) -> list[str]:
    """Return the "Situação" of the rows that are not hidden."""
    rows = []
    for row in range(page.table.rowCount()):
        item = page.table.item(row, COL_STATUS)
        if item is not None and not page.table.isRowHidden(row):
            rows.append(item.text())
    return rows


def test_the_situation_and_the_filter_follow_the_stash(
    qapp: QApplication, database: Database
) -> None:
    _red_project(database, "Grande")
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    assert _rows(page) == ["Comprar 2", "—"]

    page.missing_button.click()
    assert _rows(page) == ["Comprar 2"]

    page.step_buttons(0)[1].click()
    assert _rows(page) == ["Comprar 1"]
    page.started_menu(0).actions()[2].trigger()
    assert _rows(page) == ["Comprar 1"]
    page.search.setText("902")
    assert page.no_match.text() == "Nenhuma linha com esse código."
    page.search.clear()
    page.step_buttons(0)[1].click()
    assert page.table.isHidden()
    assert page.no_match.text() == "Nada falta comprar de Anchor."

    page.step_buttons(0)[0].click()
    assert _rows(page) == ["Comprar 1"]
    page.all_button.click()
    assert _rows(page) == ["Comprar 1", "—"]


def test_the_warning_and_the_filter_follow_the_chosen_project(
    qapp: QApplication, database: Database
) -> None:
    red = _red_project(database, "Grande")
    mixed = _add(database, "Enfeite", _chart(MIXED[:3]))
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    warning = "1 cor sem linha de um catálogo não entra na conta: Enfeite (Verde)"
    assert page.left_out_text.text() == warning
    assert not page.left_out.isHidden()

    page.missing_button.click()
    box = page.project_box
    box.setCurrentIndex(box.findData(red))
    assert page.left_out.isHidden()
    assert _rows(page) == ["Comprar 2"]

    box.setCurrentIndex(box.findData(mixed))
    assert page.left_out_text.text() == warning
    assert _rows(page) == ["Comprar 1"]


def test_a_long_warning_scrolls_and_a_small_window_keeps_the_situation(
    qapp: QApplication, database: Database
) -> None:
    colors = tuple(_color(f"Cor sem linha {number}") for number in range(80))
    _add(database, "Enorme", _chart(colors))
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    window.show()

    window.resize(MINIMUM_WINDOW)
    qapp.processEvents()

    assert page.left_out_scroll.verticalScrollBar().maximum() > 0
    assert page.table.height() > page.left_out.height()
    assert page.table.isColumnHidden(COL_STATUS)
    name = page.table.item(0, COL_THREAD)
    assert name is not None
    assert name.text() == "Anchor 00901\npedem —"
    page.started_menu(0).actions()[2].trigger()
    assert page.table.columnWidth(COL_THREAD) >= 140

    window.resize(1366, 768)
    qapp.processEvents()
    assert name.text() == "Anchor 00901"
    assert not page.table.isColumnHidden(COL_STATUS)
    window.close()


def test_a_closed_warning_only_comes_back_for_a_new_color(
    qapp: QApplication, database: Database
) -> None:
    def notice() -> LeftOutNotice:
        window = _window(database)
        window.show_screen(Screen.THREADS)
        return window.threads_page.left_out

    _add(database, "Primeiro", _chart(MIXED[:3]))
    first = notice()
    assert not first.isHidden()
    first.close_button.click()
    assert first.isHidden()
    assert notice().isHidden()

    _add(database, "Segundo", _chart(MIXED[:3]))
    assert not notice().isHidden()


def test_the_filter_buttons_fit_their_bold_text(
    qapp: QApplication, database: Database
) -> None:
    button = _window(database).threads_page.missing_button
    button.ensurePolished()
    font = QFont(button.font())
    font.setBold(True)

    assert button.sizeHint().width() > QFontMetrics(font).horizontalAdvance(
        button.text()
    )


def test_the_missing_filter_names_the_projects_of_each_thread(
    qapp: QApplication, database: Database
) -> None:
    _red_project(database, "Primeiro")
    _red_project(database, "Segundo")
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    item = page.table.item(0, COL_THREAD)
    assert item is not None
    assert "Primeiro" not in item.toolTip()

    page.missing_button.click()
    assert sorted(item.toolTip().split(" · ")) == ["Primeiro (2)", "Segundo (2)"]

    page.all_button.click()
    assert item.toolTip() == ""


def test_the_rows_are_numbered_as_the_list_shows_them(
    qapp: QApplication, database: Database
) -> None:
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)

    def numbers() -> list[str]:
        items = [
            page.table.item(row, COL_NUMBER)
            for row in range(page.table.rowCount())
            if not page.table.isRowHidden(row)
        ]
        return [item.text() for item in items if item is not None]

    assert numbers() == ["1", "2"]
    page.search.setText("902")
    assert numbers() == ["1"]
    assert page.table.horizontalHeader().visualIndex(COL_NUMBER) == 0


def _shown(page: ThreadsPage) -> list[str]:
    """Return the threads of the rows that are not hidden."""
    items = [
        (row, page.table.item(row, COL_THREAD)) for row in range(page.table.rowCount())
    ]
    return [
        item.text().split()[-1]
        for row, item in items
        if item is not None and not page.table.isRowHidden(row)
    ]


def test_a_project_lists_its_threads_even_the_finished_ones(
    qapp: QApplication, database: Database
) -> None:
    colors = (_color("r", "Anchor", "901"), _color("b", "Anchor", "902"))
    project = _add(database, "Flor", _chart(colors, rows=20))
    SqliteProgressRepository(database).apply(
        project, [(row, 0) for row in range(20)], []
    )
    window = _window(database)
    green = Thread("Anchor", "00903", (40, 180, 40))
    SqliteThreadRepository(database).replace_brands([RED, BLUE, green])
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    assert _shown(page) == ["00901", "00902", "00903"]

    page.project_box.setCurrentIndex(page.project_box.findData(project))
    assert _shown(page) == ["00901", "00902"]

    page.owned_button.click()
    assert page.no_match.text() == "Nenhuma linha com meadas ainda."
    # A thread the project does not use stays out, even when the person has it.
    page.step_buttons(0)[1].click()
    page.step_buttons(2)[1].click()
    assert _shown(page) == ["00901"]

    page.missing_button.click()
    assert _shown(page) == ["00902"]

    page.all_button.click()
    page.project_box.setCurrentIndex(0)
    assert _shown(page) == ["00901", "00902", "00903"]


def test_a_project_without_catalog_threads_says_so(
    qapp: QApplication, database: Database
) -> None:
    project = _add(database, "Enfeite", _chart((_color("Verde"),)))
    window = _window(database)
    page = window.threads_page
    window.show_screen(Screen.THREADS)

    page.project_box.setCurrentIndex(page.project_box.findData(project))

    assert page.table.isHidden()
    assert page.no_match.text() == "Nenhuma linha Anchor neste projeto."
