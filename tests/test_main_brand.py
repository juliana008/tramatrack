"""Catalogs in a PDF table and the main brand (RF39, RF40), with invented threads."""

from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtWidgets import QApplication, QDialog

from tramatrack.application.ports import (
    UNKNOWN_BRAND,
    CatalogBrandError,
    NoColorChartError,
    UnreadableCatalogError,
)
from tramatrack.application.settings import SHOW_EQUIVALENT, ManageSettings
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Rgb
from tramatrack.domain.equivalents import equivalent_name
from tramatrack.domain.grid import Grid
from tramatrack.domain.legend import LegendEntry
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.pdf_code_table import PdfCodeTableReader
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.pdf_thread_table import (
    FirstCatalogReader,
    PdfThreadTableReader,
)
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
from tramatrack.ui.brand_dialogs import BrandNameDialog, EquivalentDialog
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.threads_page import COL_EQUIVALENT, COL_STATUS, ThreadsPage

RED = (200, 30, 40)
BLUE = (20, 40, 190)
WHITE = (255, 255, 255)

CATALOG = [
    Thread("Anchor", "46", RED, dmc=("666",)),
    Thread("Anchor", "133", BLUE),
    Thread("DMC", "666", RED),
    Thread("DMC", "798", BLUE),
    Thread("Fio Azul", "12", RED, color_name="Tomate"),
    Thread("Fio Azul", "13", BLUE, color_name="Mar"),
]

Text = tuple[float, float, str]
"""Left and baseline of a text, in points."""


def _pdf(
    path: Path,
    pages: Sequence[Sequence[Text]],
    boxes: Sequence[tuple[pymupdf.Rect, Rgb]] = (),
) -> Path:
    document = pymupdf.open()
    for texts in pages:
        page = document.new_page()
        for rect, rgb in boxes:
            page.draw_rect(rect, color=None, fill=[value / 255 for value in rgb])
        for left, top, text in texts:
            page.insert_text((left, top), text, fontsize=9)
    document.save(path)
    document.close()
    return path


def _found(path: Path) -> list[tuple[str, str, Rgb]]:
    threads = PdfCodeTableReader().read(path)
    assert {item.brand for item in threads} == {UNKNOWN_BRAND}
    return [(item.code, item.color_name, item.rgb) for item in threads]


def test_reads_a_table_that_goes_on_in_another_page(tmp_path: Path) -> None:
    first = [
        (50, 40, "Tabela de cores"),
        (50, 60, "Código"),
        (120, 60, "Nome"),
        (300, 60, "Cor"),
        (50, 80, "007"),
        (120, 80, "Azul do mar muito escuro"),
        (290, 80, "#0A1b2C"),
        # A name in two lines, around the middle of its row.
        (50, 100, "8 B"),
        (120, 95, "Verde"),
        (120, 105, "limão"),
        (290, 100, "#00FF00"),
        (50, 120, "Cores novas"),
        (50, 140, "9"),
        (290, 140, "#010203"),
    ]
    second = [(50, 60, "10"), (120, 60, "Rosa"), (290, 60, "#FF00FF"), (50, 800, "2")]

    assert _found(_pdf(tmp_path / "a.pdf", [first, second])) == [
        ("007", "Azul do mar muito escuro", (10, 27, 44)),
        ("8 B", "Verde limão", (0, 255, 0)),
        ("9", "", (1, 2, 3)),
        ("10", "Rosa", (255, 0, 255)),
    ]


def test_reads_tables_side_by_side_with_painted_colors(tmp_path: Path) -> None:
    texts = []
    boxes = [(pymupdf.Rect(40, 70, 500, 86), (240, 240, 240))]
    for left, code, name, rgb in ((50, "1", "Rubi", RED), (300, "2", "Neve", WHITE)):
        texts += [
            (left, 60, "Código"),
            (left + 60, 60, "Nome"),
            (left + 150, 60, "Cor"),
        ]
        texts += [(left, 80, code), (left + 60, 80, name)]
        boxes.append((pymupdf.Rect(left + 140, 72, left + 180, 84), rgb))

    assert _found(_pdf(tmp_path / "a.pdf", [texts], boxes)) == [
        ("1", "Rubi", RED),
        ("2", "Neve", WHITE),
    ]


def test_a_pdf_without_the_table_is_refused(tmp_path: Path) -> None:
    texts = [(50, 60, "Código"), (120, 60, "Nome"), (50, 80, "1")]
    with pytest.raises(NoColorChartError):
        PdfCodeTableReader().read(_pdf(tmp_path / "a.pdf", [texts]))
    damaged = tmp_path / "b.pdf"
    damaged.write_bytes(b"nothing")
    with pytest.raises(UnreadableCatalogError):
        PdfCodeTableReader().read(damaged)


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "data" / "tramatrack.db") as database:
        SqliteThreadRepository(database).replace_brands(CATALOG)
        yield database


@pytest.fixture
def settings(database: Database) -> ManageSettings:
    return ManageSettings(SqliteSettingsRepository(database))


@pytest.fixture
def catalog(database: Database, settings: ManageSettings) -> ManageThreadCatalog:
    readers = [PdfThreadTableReader(), PdfThreadCatalogReader(), PdfCodeTableReader()]
    return ManageThreadCatalog(
        FirstCatalogReader(readers),
        SqliteThreadRepository(database),
        settings.main_brand,
    )


def _small_table(path: Path) -> Path:
    texts = [(50, 60, "Código"), (120, 60, "Nome"), (300, 60, "Cor")]
    texts += [(50, 80, "77"), (120, 80, "Uva"), (300, 80, "#600080")]
    return _pdf(path, [texts])


def test_the_brand_of_a_pdf_must_be_given(
    tmp_path: Path, catalog: ManageThreadCatalog
) -> None:
    path = _small_table(tmp_path / "a.pdf")
    with pytest.raises(CatalogBrandError):
        catalog.import_catalog(path, "  ")

    assert catalog.import_catalog(path, " fio  azul ").brands == ("Fio Azul",)

    assert [item.name for item in catalog.threads("Fio Azul")] == ["Fio Azul 77"]
    assert len(catalog.threads("Anchor")) == 2


def test_the_window_asks_the_brand_of_a_pdf(
    qapp: QApplication,
    tmp_path: Path,
    catalog: ManageThreadCatalog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _small_table(tmp_path / "a.pdf")
    answers = ["", "Lã & Cia"]

    def answer(dialog: BrandNameDialog) -> int:
        dialog.accept()
        assert not dialog.error.isHidden()
        dialog.field.setText(answers.pop(0))
        if not dialog.name:
            return QDialog.DialogCode.Rejected.value
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(BrandNameDialog, "exec", answer)
    window = MainWindow(thread_catalog=catalog, choose_catalog=lambda: path)
    page = window.threads_page

    page.change_button.click()
    assert catalog.brands() == ["Anchor", "DMC", "Fio Azul"]

    page.change_button.click()
    assert page.toast.message.text() == "1 cor Lã & Cia importada."
    assert page.brand == "Lã & Cia"
    window.show_screen(Screen.SETTINGS)
    assert list(window.settings_page.main_buttons) == catalog.brands()


def test_a_choice_without_a_catalog_falls_back_to_anchor(
    catalog: ManageThreadCatalog, settings: ManageSettings
) -> None:
    settings.set_main_brand("Sumiu")

    assert catalog.main_brand() == "Anchor"


def test_the_brand_of_the_equivalents_is_never_the_main_one(
    settings: ManageSettings, database: Database
) -> None:
    assert settings.equivalent_brand("Anchor") == "DMC"
    assert settings.equivalent_brand("Fio Azul") == "Anchor"
    # Turned off in an earlier version.
    SqliteSettingsRepository(database).set(SHOW_EQUIVALENT, "no")
    assert settings.equivalent_brand("Anchor") == ""
    settings.set_equivalent_brand("DMC")
    assert settings.equivalent_brand("Fio Azul") == "DMC"
    assert settings.equivalent_brand("DMC") == "Anchor"


def test_equivalents_between_any_brands() -> None:
    anchor, dmc, blue = CATALOG[:2], CATALOG[2:4], CATALOG[4:]

    assert equivalent_name(blue[0], "Anchor", anchor) == "Anchor 46"
    assert equivalent_name(blue[1], "DMC", dmc) == "DMC 798"
    assert equivalent_name(dmc[0], "Anchor", anchor) == "Anchor 46"
    assert equivalent_name(anchor[0], "DMC", []) == "DMC 666"
    assert equivalent_name(anchor[0], "Anchor", anchor) == ""
    assert equivalent_name(blue[0], "Anchor", []) == ""
    special = Thread("Fio Azul", "99", RED, solid=False)
    assert equivalent_name(special, "Anchor", anchor) == ""


@pytest.mark.parametrize(
    ("main", "legend", "expected"),
    [
        ("Fio Azul", ("DMC", "666"), ("Fio Azul", "12", "DMC", "666")),
        ("Fio Azul", ("Anchor", "0046"), ("Fio Azul", "12", "Anchor", "46")),
        ("Fio Azul", ("fio azul", "013"), ("Fio Azul", "13", "", "")),
        ("DMC", ("Anchor", "46"), ("DMC", "666", "Anchor", "46")),
        ("DMC", ("DMC", "0666"), ("DMC", "666", "", "")),
        ("Anchor", ("DMC", "666"), ("Anchor", "46", "DMC", "666")),
    ],
)
def test_the_legend_gives_way_to_the_main_brand(
    main: str, legend: tuple[str, str], expected: tuple[str, str, str, str]
) -> None:
    colors = ColorList.of(ChartColors((RED,), ((0,),)), (LegendEntry(RED, *legend),))
    threads = [item for item in CATALOG if item.brand == main]

    group = colors.with_threads(threads, CATALOG).groups[0]

    assert (group.brand, group.code, group.legend_brand, group.legend_code) == expected
    assert group.suggested == bool(expected[2])


def test_the_picker_keeps_the_brand_the_color_has(
    catalog: ManageThreadCatalog, settings: ManageSettings
) -> None:
    settings.set_main_brand("Fio Azul")

    assert [item.name for item in catalog.nearest(RED)] == [
        "Fio Azul 12",
        "Fio Azul 13",
    ]
    names = {item.name for item in catalog.nearest(RED, "", "anchor")}
    assert names == {"Fio Azul 12", "Fio Azul 13", "Anchor 46", "Anchor 133"}


def _cells(page: ThreadsPage, column: int) -> list[str]:
    items = [page.table.item(row, column) for row in range(page.table.rowCount())]
    return [item.text() for item in items if item is not None]


def test_changing_the_main_brand_keeps_the_projects(
    qapp: QApplication,
    database: Database,
    catalog: ManageThreadCatalog,
    settings: ManageSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    projects, charts = (
        SqliteProjectRepository(database),
        SqliteChartRepository(database),
    )
    project = projects.add("Gato", datetime.now(UTC))
    grid = Grid(100, 20, (0, 0), (100, 0), (100, 20), (0, 20))
    colors = (
        ChartColor("Vermelho", RED, "a", "Anchor", "46"),
        ChartColor("Mar", BLUE, "b", "Fio Azul", "13"),
    )
    chart = StitchChart(grid, colors, ((0,) * 100,) * 19 + ((1,) * 100,))
    charts.save(project.id, chart)
    window = MainWindow(
        settings=settings,
        thread_catalog=catalog,
        stash=ManageStash(SqliteStashRepository(database)),
        skein_counter=CountSkeinsNeeded(
            projects,
            charts,
            SqliteProgressRepository(database),
            settings.default_fabric_setup,
        ),
    )
    asked: list[tuple[str, list[str]]] = []

    def answer(dialog: EquivalentDialog) -> int:
        buttons = dialog.chooser.buttons
        offered = [name for name, button in buttons.items() if not button.isHidden()]
        asked.append((dialog.chooser.brand, offered))
        buttons["DMC"].click()
        return QDialog.DialogCode.Accepted.value

    monkeypatch.setattr(EquivalentDialog, "exec", answer)
    page, options = window.threads_page, window.settings_page
    assert options.main_buttons["Anchor"].isChecked()
    assert options.equivalent_chooser.buttons["Anchor"].isHidden()

    options.main_buttons["Fio Azul"].click()
    options.main_buttons["Fio Azul"].click()

    assert asked == [("Anchor", ["Anchor", "DMC", ""])]
    assert settings.main_brand() == "Fio Azul"
    assert options.equivalent_chooser.brand == "DMC"
    assert charts.load(project.id) == chart
    window.show_screen(Screen.THREADS)
    assert page.brand == "Fio Azul"
    assert _cells(page, COL_EQUIVALENT) == ["DMC 666", "DMC 798"]
    assert "Equivalências DMC" in page.footer.text()
    assert "conversão" not in page.footer.text()
    assert _cells(page, COL_STATUS) == ["—", "Comprar 1"]
    assert page.left_out.isHidden()

    page.shopping_button.click()
    assert window._threads_presenter is not None
    dialog = window._threads_presenter.shopping_dialog
    assert dialog is not None
    assert "- Fio Azul 13: 1 meada\n- Anchor 46: 2 meadas" in dialog.text()
    dialog.close()

    page.brand_buttons["Anchor"].click()
    assert _cells(page, COL_STATUS) == ["Comprar 2", "—"]
    options.equivalent_chooser.buttons[""].click()
    window.show_screen(Screen.THREADS)
    page.brand_buttons["Fio Azul"].click()
    assert page.table.isColumnHidden(COL_EQUIVALENT)


def test_closing_the_question_keeps_the_equivalents(
    qapp: QApplication,
    catalog: ManageThreadCatalog,
    settings: ManageSettings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        EquivalentDialog, "exec", lambda _self: QDialog.DialogCode.Rejected.value
    )
    settings.set_equivalent_brand("DMC")
    window = MainWindow(settings=settings, thread_catalog=catalog)

    window.settings_page.main_buttons["DMC"].click()

    assert catalog.main_brand() == "DMC"
    assert window.settings_page.equivalent_chooser.brand == "Anchor"
