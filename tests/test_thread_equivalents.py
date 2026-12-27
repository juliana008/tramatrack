"""Catalog tables and equivalents (RF40), with invented catalogs."""

from collections.abc import Iterator, Sequence
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.ports import NoColorChartError
from tramatrack.application.settings import ManageSettings
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Rgb, Sensitivity
from tramatrack.domain.equivalents import anchor_equivalent, dmc_equivalent
from tramatrack.domain.grid import Grid
from tramatrack.domain.legend import LegendEntry
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread, search_threads, thread_key
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.pdf_thread_table import (
    FirstCatalogReader,
    PdfThreadTableReader,
)
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_settings_repository import (
    SqliteSettingsRepository,
)
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.color_step import NOTE_ROLE, ColorStep
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.threads_page import (
    COL_EQUIVALENT,
    COL_NEED,
    COL_THREAD,
    ThreadsPage,
)

RED = (192, 32, 48)
GREEN = (32, 128, 64)
WHITE = (250, 250, 250)

Cell = str | tuple[str, ...] | list[Rgb]
"""Text of a cell, its lines, or the tones drawn in it."""


def _hex(rgb: Rgb) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _table(
    document: pymupdf.Document,
    title: str,
    headings: Sequence[tuple[float, str]],
    rows: Sequence[Sequence[Cell]],
) -> None:
    """Draw a page of the table layout: title, headings and centered cells."""
    page = document.new_page()
    if title:
        page.insert_text((45, 40), title, fontsize=10)
    for left, heading in headings:
        page.insert_text((left, 57), heading, fontsize=7)
    top = 62.0
    for row in rows:
        height = max([15.0] + [10.0 * len(c) for c in row if isinstance(c, tuple)])
        middle = top + height / 2
        for (left, _), cell in zip(headings, row, strict=True):
            if isinstance(cell, list):
                for i, tone in enumerate(cell):
                    box = pymupdf.Rect(left + i * 30, top, left + i * 30 + 30, top + 14)
                    fill = tuple(value / 255 for value in tone)
                    page.draw_rect(box, color=None, fill=fill)
                continue
            lines = cell if isinstance(cell, tuple) else (cell,)
            first = middle - 4.5 * (len(lines) - 1) + 2.5
            for i, line in enumerate(lines):
                page.insert_text((left, first + 9 * i), line, fontsize=7)
        top += height
    page.insert_text((40, 815), "Catálogo de meadas Teste", fontsize=7)


ANCHOR_HEADINGS = (
    (50, "Código"),
    (86, "Cor"),
    (120, "Nome (inglês)"),
    (220, "Nome (português)"),
    (327, "Família de cor"),
    (407, "DMC próxima"),
    (469, "Hex"),
)
PLAIN_HEADINGS = ((52, "Código"), (90, "Cor"), (140, "Nome"), (300, "Hex"))
TONE_HEADINGS = ((52, "Código"), (108, "Nome"), (280, "Tons principais"))


def _solid_row(code: str, name: str, dmc: Cell, rgb: Rgb) -> list[Cell]:
    return [code, "", "Some name", name, "Family", dmc, _hex(rgb)]


def _anchor_pdf(path: Path) -> Path:
    document = pymupdf.open()
    document.new_page().insert_text((40, 60), "Catálogo de meadas Anchor")
    _table(
        document,
        "Anchor Mouliné — cores lisas",
        ANCHOR_HEADINGS,
        [
            _solid_row("2", "Branco", ("Blanc, 3865",), WHITE),
            _solid_row("46", "Vermelho", "666", RED),
        ],
    )
    # A page that goes on with the section has no title.
    _table(
        document,
        "",
        ANCHOR_HEADINGS,
        [
            _solid_row("229", "Verde médio", ("910, 909,", "3818"), GREEN),
            _solid_row("900", "Sem igual", "—", (10, 10, 10)),
        ],
    )
    _table(
        document,
        "Matizadas — série 1201 a 1220",
        TONE_HEADINGS,
        [["1201", "Pink", [WHITE, WHITE, RED, GREEN, GREEN]]],
    )
    document.save(path)
    document.close()
    return path


def _dmc_pdf(path: Path) -> Path:
    document = pymupdf.open()
    document.new_page().insert_text((40, 60), "Catálogo de meadas DMC")
    _table(
        document,
        "Mouliné Spécial — cores sólidas",
        PLAIN_HEADINGS,
        [
            ["Blanc", "", "Branco", _hex(WHITE)],
            ["310", "", "Preto", _hex((0, 0, 0))],
            ["666", "", "Vermelho", _hex(RED)],
        ],
    )
    _table(
        document,
        "Satin — acetinadas",
        PLAIN_HEADINGS,
        [["S666", "", "Red", _hex(RED)]],
    )
    _table(
        document,
        "Coloris — quatro cores na mesma meada",
        ((52, "Código"), (140, "Nome"), (300, "Sólida 1")),
        [["4500", "Gardens", "3052"]],
    )
    _table(
        document,
        "Descontinuadas 3880 a 3895",
        ((52, "Código"), (140, "Nome"), (300, "Substituta sugerida")),
        [["3880", "Old pink", "3722"]],
    )
    document.save(path)
    document.close()
    return path


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "data" / "tramatrack.db") as database:
        yield database


@pytest.fixture
def catalog(database: Database) -> ManageThreadCatalog:
    return ManageThreadCatalog(
        FirstCatalogReader([PdfThreadTableReader(), PdfThreadCatalogReader()]),
        SqliteThreadRepository(database),
    )


def test_reads_the_colors_names_and_codes_of_the_tables(tmp_path: Path) -> None:
    threads = PdfThreadTableReader().read(_anchor_pdf(tmp_path / "a.pdf"))

    found = {t.code: (t.color_name, t.rgb, t.solid, t.dmc) for t in threads}
    assert found == {
        "2": ("Branco", WHITE, True, ("Blanc", "3865")),
        "46": ("Vermelho", RED, True, ("666",)),
        "229": ("Verde médio", GREEN, True, ("910", "909", "3818")),
        "900": ("Sem igual", (10, 10, 10), True, ()),
        "1201": ("Pink", RED, False, ()),
    }
    assert {t.brand for t in threads} == {"Anchor"}


def test_tables_without_a_color_are_left_out(tmp_path: Path) -> None:
    threads = PdfThreadTableReader().read(_dmc_pdf(tmp_path / "d.pdf"))

    assert [(t.code, t.solid) for t in threads] == [
        ("Blanc", True),
        ("310", True),
        ("666", True),
        ("S666", False),
    ]


def test_another_pdf_is_not_a_catalog(tmp_path: Path) -> None:
    document = pymupdf.open()
    document.new_page().insert_text((40, 60), "Um texto qualquer")
    document.save(tmp_path / "x.pdf")

    for reader in (PdfThreadTableReader(), FirstCatalogReader([])):
        with pytest.raises(NoColorChartError):
            reader.read(tmp_path / "x.pdf")


def test_importing_replaces_only_that_brand_and_keeps_the_stash(
    tmp_path: Path, database: Database, catalog: ManageThreadCatalog
) -> None:
    stash = SqliteStashRepository(database)
    stash.save(thread_key("Anchor", "00046"), Stock(2))
    SqliteThreadRepository(database).replace_brands(
        [Thread("Anchor", "00046", RED), Thread("Anchor", "00999", RED)]
    )

    dmc = catalog.import_catalog(_dmc_pdf(tmp_path / "d.pdf"))
    assert [t.code for t in catalog.threads()] == ["00046", "00999"]
    anchor = catalog.import_catalog(_anchor_pdf(tmp_path / "a.pdf"))

    assert (dmc.brands, anchor.brands) == (("DMC",), ("Anchor",))
    assert [t.code for t in catalog.threads()] == ["2", "46", "229", "900", "1201"]
    assert [t.code for t in catalog.threads("DMC")] == ["Blanc", "310", "666", "S666"]
    assert stash.load() == {("anchor", "46"): Stock(2)}


def test_leading_zeros_do_not_matter_in_the_search_or_the_project() -> None:
    thread = Thread("Anchor", "46", RED)
    grid = Grid(1, 1, (0, 0), (1, 0), (1, 1), (0, 1))
    color = ChartColor("Cor 1", RED, "a", brand="Anchor", code="00046")

    assert search_threads([thread], "00046") == [thread]
    shown = StitchChart(grid, (color,), ((0,),)).spelled_as([thread])
    assert shown.colors[0].code == "46"


ANCHORS = [
    Thread("Anchor", "1", WHITE, dmc=("B5200",)),
    Thread("Anchor", "9", (120, 20, 30), dmc=("321", "666")),
    Thread("Anchor", "46", RED, dmc=("666",)),
    Thread("Anchor", "229", GREEN),
    Thread("Anchor", "1201", RED, solid=False),
]
DMCS = [
    Thread("DMC", "910", GREEN),
    Thread("DMC", "666", RED),
    Thread("DMC", "E321", RED, solid=False),
]


def test_the_listed_dmc_code_comes_before_the_nearest_color() -> None:
    def anchor(code: str, rgb: Rgb = (0, 0, 0)) -> str:
        found = anchor_equivalent(code, ANCHORS, DMCS, rgb)
        assert found is not None
        return found.code

    assert anchor("666", (120, 20, 30)) == "46"
    assert anchor("b5200") == "1"
    assert anchor("910") == "229"
    # A metallic thread gets the nearest solid color, never a variegated one.
    assert anchor("E321") == "46"
    assert anchor_equivalent("666", [], DMCS, RED) is None


def test_the_dmc_suggested_for_an_anchor_thread() -> None:
    by_code = {thread.code: thread for thread in ANCHORS}

    assert dmc_equivalent(by_code["9"], DMCS) == "321"
    assert dmc_equivalent(by_code["229"], DMCS) == "910"
    assert dmc_equivalent(by_code["229"], []) == ""
    assert dmc_equivalent(by_code["1201"], DMCS) == ""


def test_a_dmc_code_of_the_legend_becomes_a_suggested_anchor_thread() -> None:
    found = ChartColors((RED, WHITE), ((0, 1),))
    legend = (LegendEntry(RED, "DMC", "666"),)

    colors = ColorList.of(found, legend).with_threads(ANCHORS, DMCS)

    first = colors.groups[0]
    assert (first.brand, first.code, first.suggested) == ("Anchor", "46", True)
    assert first.legend_dmc == "666"
    merged = colors.merge([0, 1]).groups[0]
    assert merged.legend_dmc == "666"
    chosen = colors.set_thread(0, ANCHORS[0]).groups[0]
    assert (chosen.code, chosen.suggested, chosen.legend_dmc) == ("1", False, "666")


def test_the_colors_step_shows_the_legend_or_the_equivalent(
    qapp: QApplication,
) -> None:
    found = ChartColors((RED, GREEN), ((0, 1),))
    colors = ColorList.of(found, (LegendEntry(RED, "DMC", "666"),)).with_threads(
        ANCHORS, DMCS
    )
    step = ColorStep()
    step.set_equivalents(lambda brand, code: "910")

    step.show_colors(colors, Sensitivity())

    notes = []
    for row in range(2):
        item = step.table.item(row, 4)
        assert item is not None
        notes.append(item.data(NOTE_ROLE))
    assert notes == [
        "sugestão\nlegenda: DMC 666",
        "sugestão\nequivalente sugerido: DMC 910",
    ]


def _codes(page: ThreadsPage, column: int = COL_THREAD) -> list[str]:
    items = [
        page.table.item(row, column)
        for row in range(page.table.rowCount())
        if not page.table.isRowHidden(row)
    ]
    return [item.text() for item in items if item is not None]


def test_the_screen_has_a_tab_for_each_brand(
    qapp: QApplication,
    tmp_path: Path,
    database: Database,
    catalog: ManageThreadCatalog,
) -> None:
    stash = SqliteStashRepository(database)
    settings = ManageSettings(SqliteSettingsRepository(database))
    files = [_anchor_pdf(tmp_path / "a.pdf"), _dmc_pdf(tmp_path / "d.pdf")]
    window = MainWindow(
        thread_catalog=catalog,
        choose_catalog=lambda: files.pop(0),
        stash=ManageStash(stash),
        settings=settings,
    )
    page = window.threads_page
    window.resize(1366, 768)
    window.show()

    page.import_button.click()
    assert page.toast.message.text() == "5 cores Anchor importadas."
    assert _codes(page)[:2] == ["Anchor 2", "Anchor 46"]
    assert _codes(page, COL_EQUIVALENT) == [
        "DMC Blanc",
        "DMC 666",
        "DMC 910",
        "—",
        "—",
    ]
    assert page.footer.isVisibleTo(page)
    page.brand_buttons["DMC"].click()
    assert "Nenhum catálogo DMC" in page.no_match.text()

    page.change_button.click()
    assert page.toast.message.text() == "4 cores DMC importadas."
    assert page.brand == "DMC"
    assert _codes(page) == ["DMC Blanc", "DMC 310", "DMC 666", "DMC S666"]
    assert page.table.isColumnHidden(COL_NEED)
    assert page.table.isColumnHidden(COL_EQUIVALENT)
    assert page.missing_button.isHidden() and page.shopping_button.isHidden()
    page.step_buttons(2)[1].click()
    assert stash.load() == {("dmc", "666"): Stock(1)}
    page.owned_button.click()
    assert _codes(page) == ["DMC 666"]

    page.brand_buttons["Anchor"].click()
    assert _codes(page) == []
    page.all_button.click()
    window.settings_page.equivalent_switch.click()
    assert not settings.show_equivalent()
    page.brand_buttons["Anchor"].click()
    assert page.table.isColumnHidden(COL_EQUIVALENT)
    assert page.footer.isHidden()
    window.close()
