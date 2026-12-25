"""Skeins each project asks for (RF43), with invented threads and charts."""

from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.settings import ManageSettings
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, HalfStitch
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.grid import Grid
from tramatrack.domain.project import ProjectStatus
from tramatrack.domain.skeins_needed import (
    ColorStitches,
    SkeinNeed,
    skein_need,
    skeins_for,
    skeins_of_thread,
    stitches_left,
)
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
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.responsive import MINIMUM_WINDOW
from tramatrack.ui.screens import Screen
from tramatrack.ui.threads_page import COL_NEED, COL_THREAD, ThreadsPage

RED = Thread("Anchor", "00901", (180, 40, 40))
BLUE = Thread("Anchor", "00902", (40, 40, 180))
RED_KEY = ("anchor", "901")
BLUE_KEY = ("anchor", "902")
AIDA_14 = FabricSetup(14, 2)


def _grid(cols: int, rows: int) -> Grid:
    return Grid(cols, rows, (0, 0), (cols, 0), (cols, rows), (0, rows))


def _color(name: str, code: str = "", *, fabric: bool = False) -> ChartColor:
    brand = "Anchor" if code else ""
    return ChartColor(name, (1, 2, 3), name, brand, code, fabric)


def _red_chart(rows: int, cols: int = 100) -> StitchChart:
    """Return a chart with a red stitch in every cell."""
    return StitchChart(_grid(cols, rows), (_color("r", "901"),), ((0,) * cols,) * rows)


@pytest.mark.parametrize(
    ("setup", "stitches"),
    [
        (FabricSetup(11, 2), 1375),
        (FabricSetup(14, 2), 1750),
        (FabricSetup(16, 2), 2000),
        (FabricSetup(18, 2), 2250),
        (FabricSetup(14, 1), 3500),
        (FabricSetup(18, 3), 1500),
    ],
)
def test_a_skein_gives_so_many_stitches_plus_the_spare(
    setup: FabricSetup, stitches: int
) -> None:
    assert skeins_for(Fraction(stitches), setup) == Fraction(6, 5)


@pytest.mark.parametrize(
    ("stitches", "skeins"),
    [(0, 0), (1, 1), (2000, 2), (4375, 3), (4376, 4), (8750, 6), (17500, 12)],
)
def test_an_exact_number_of_skeins_is_not_rounded_up(
    stitches: int, skeins: int
) -> None:
    need = skein_need([ColorStitches(RED_KEY, Fraction(stitches))], AIDA_14)

    assert need.total == skeins
    assert skeins_of_thread([need], RED_KEY) == skeins
    assert skeins_of_thread([need], BLUE_KEY) == 0


def test_stitches_left_skip_the_fabric_and_what_is_done() -> None:
    chart = StitchChart(
        _grid(4, 2),
        (
            _color("f", "900", fabric=True),
            _color("a", "00901"),
            _color("b", "901"),
            _color("c"),
            _color("d", "902"),
        ),
        ((0, 1, 1, 2), (3, 3, 4, 0)),
        (HalfStitch(0, 0, 1), HalfStitch(0, 1, 4), HalfStitch(1, 3, 0)),
    )

    assert stitches_left(chart) == (
        # Both reds are the same thread, and the half on the fabric counts.
        ColorStitches(RED_KEY, Fraction(7, 2)),
        ColorStitches(BLUE_KEY, Fraction(3, 2)),
        ColorStitches(None, Fraction(2)),
    )
    # The blue half is done with the cell it is in.
    assert stitches_left(chart, [(0, 1), (1, 2), (1, 0), (1, 1)]) == (
        ColorStitches(RED_KEY, Fraction(5, 2)),
    )


def test_the_total_rounds_each_color_and_counts_the_ones_without_a_thread() -> None:
    need = SkeinNeed(
        {RED_KEY: Fraction(1, 3), BLUE_KEY: Fraction(2)},
        (Fraction(1, 10), Fraction(1, 10)),
    )

    assert need.total == 5


def test_projects_share_a_skein_when_added_up() -> None:
    small = SkeinNeed({RED_KEY: Fraction(1, 3)})
    large = SkeinNeed({RED_KEY: Fraction(3, 2)})

    assert skeins_of_thread([small, small], RED_KEY) == 1
    assert skeins_of_thread([small, large], RED_KEY) == 2


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def settings(database: Database) -> ManageSettings:
    return ManageSettings(SqliteSettingsRepository(database))


def _counter(database: Database, settings: ManageSettings) -> CountSkeinsNeeded:
    return CountSkeinsNeeded(
        SqliteProjectRepository(database),
        SqliteChartRepository(database),
        SqliteProgressRepository(database),
        settings.default_fabric_setup,
    )


def _add(database: Database, name: str, chart: StitchChart | None) -> int:
    project = SqliteProjectRepository(database).add(name, datetime.now(UTC))
    if chart is not None:
        SqliteChartRepository(database).save(project.id, chart)
    return project.id


def _needs(database: Database, settings: ManageSettings) -> dict[str, int]:
    return {
        item.project.name: item.need.total
        for item in _counter(database, settings).run()
    }


def test_only_open_projects_ask_for_skeins(
    database: Database, settings: ManageSettings
) -> None:
    projects = SqliteProjectRepository(database)
    progress = SqliteProgressRepository(database)
    paused = _add(database, "Pausado", _red_chart(20))
    projects.set_status(paused, ProjectStatus.PAUSED)
    trashed = _add(database, "Lixeira", _red_chart(20))
    projects.move_to_trash(trashed, datetime.now(UTC))
    finished = _add(database, "Pronto", _red_chart(1))
    progress.apply(finished, [(0, col) for col in range(100)], [])
    _add(database, "Sem gráfico", None)
    half = _add(database, "Metade", _red_chart(20))
    progress.apply(half, [(row, col) for row in range(10) for col in range(100)], [])

    # 2000 stitches are 2 skeins; the 1000 left of the last one are 1.
    assert _needs(database, settings) == {"Pausado": 2, "Metade": 1}


def test_the_fabric_of_the_project_or_the_default_is_used(
    database: Database, settings: ManageSettings
) -> None:
    own = _add(database, "Com tecido", _red_chart(20))
    SqliteProjectRepository(database).set_fabric_setup(own, FabricSetup(14, 6))
    _add(database, "Sem tecido", _red_chart(20))
    assert _needs(database, settings) == {"Com tecido": 5, "Sem tecido": 2}

    settings.set_default_fabric_setup(FabricSetup(14, 3))

    assert _needs(database, settings) == {"Com tecido": 5, "Sem tecido": 3}


def _window(database: Database, settings: ManageSettings) -> MainWindow:
    threads = SqliteThreadRepository(database)
    threads.replace_brands([RED, BLUE])
    return MainWindow(
        settings=settings,
        thread_catalog=ManageThreadCatalog(PdfThreadCatalogReader(), threads),
        skein_counter=_counter(database, settings),
    )


def _column(page: ThreadsPage) -> list[str]:
    items = [page.table.item(row, COL_NEED) for row in range(page.table.rowCount())]
    return [item.text() for item in items if item is not None]


def test_the_linhas_screen_shows_what_the_chosen_project_asks_for(
    qapp: QApplication, database: Database, settings: ManageSettings
) -> None:
    large = _add(database, "Grande", _red_chart(20))
    chart = _red_chart(1)
    blue = replace(chart, colors=(_color("b", "902"),))
    _add(database, "Pequeno", blue)
    window = _window(database, settings)
    page = window.threads_page

    window.show_screen(Screen.THREADS)
    box = page.project_box
    assert [box.itemText(i) for i in range(box.count())] == [
        "Todos os projetos",
        "Pequeno",
        "Grande",
    ]
    assert _column(page) == ["2 meadas", "1 meada"]

    box.setCurrentIndex(box.findData(large))
    assert _column(page) == ["2 meadas", "0 meadas"]

    SqliteProgressRepository(database).apply(
        large, [(row, col) for row in range(10) for col in range(100)], []
    )
    window.show_screen(Screen.THREADS)
    assert page.project_id == large
    assert _column(page) == ["1 meada", "0 meadas"]

    SqliteProjectRepository(database).move_to_trash(large, datetime.now(UTC))
    window.show_screen(Screen.THREADS)
    assert page.project_id is None
    assert _column(page) == ["0 meadas", "1 meada"]


def test_a_small_window_writes_the_skeins_below_the_thread(
    qapp: QApplication, database: Database, settings: ManageSettings
) -> None:
    _add(database, "Grande", _red_chart(20))
    window = _window(database, settings)
    page = window.threads_page
    window.show_screen(Screen.THREADS)
    window.show()

    window.resize(MINIMUM_WINDOW)
    qapp.processEvents()
    name = page.table.item(0, COL_THREAD)
    assert name is not None
    assert name.text() == "Anchor 00901\npedem 2\nComprar 2"
    assert page.table.isColumnHidden(COL_NEED)

    window.resize(1366, 768)
    qapp.processEvents()
    assert name.text() == "Anchor 00901"
    assert not page.table.isColumnHidden(COL_NEED)
    window.close()


def test_the_import_estimates_the_skeins_as_the_choices_change(
    qapp: QApplication, database: Database, settings: ManageSettings
) -> None:
    window = _window(database, settings)
    wizard = window.import_wizard
    found = ChartColors(((180, 40, 40), (40, 40, 180)), (((0,) * 99 + (1,)),) * 20)
    window._read_grid = _grid(100, 20)
    window.color_list = ColorList.of(found)

    window._show_details()
    assert "cerca de <b>3 meadas</b> no total" in wizard.estimate.text()

    chooser = wizard.fabric_chooser
    chooser.strand_buttons[1].click()
    assert "<b>2 meadas</b>" in wizard.estimate.text()

    assert chooser.other_button is not None
    chooser.other_button.click()
    assert "<b>4 meadas</b>" in wizard.estimate.text()
    chooser.other_field.setText("20")
    chooser.other_field.textEdited.emit("20")
    assert "<b>4 meadas</b>" in wizard.estimate.text()

    window.color_list = window.color_list.set_fabric(0, True)
    window._show_details()
    assert "<b>1 meada</b>" in wizard.estimate.text()
