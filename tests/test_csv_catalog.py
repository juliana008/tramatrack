"""Catalogs of other brands in CSV, with invented threads."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.ports import (
    CatalogColumnsError,
    CatalogRowError,
    NoColorChartError,
    UnreadableCatalogError,
)
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.bundled_threads import BundledThreadRepository
from tramatrack.infrastructure.csv_thread_catalog import CsvThreadCatalogReader
from tramatrack.infrastructure.pdf_thread_table import (
    FirstCatalogReader,
    PdfThreadTableReader,
)
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.threads_page import ThreadsPage

BUNDLED = [Thread("Anchor", "1", (9, 9, 9)), Thread("DMC", "2", (8, 8, 8))]


def _csv(tmp_path: Path, text: str, encoding: str = "utf-8") -> Path:
    path = tmp_path / "linhas.csv"
    path.write_text(text, encoding=encoding)
    return path


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "data" / "tramatrack.db") as database:
        yield database


@pytest.fixture
def catalog(database: Database) -> ManageThreadCatalog:
    return ManageThreadCatalog(
        FirstCatalogReader([CsvThreadCatalogReader(), PdfThreadTableReader()]),
        BundledThreadRepository(SqliteThreadRepository(database), BUNDLED),
    )


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1252"])
@pytest.mark.parametrize("separator", [",", ";", "\t"])
def test_reads_files_of_any_spreadsheet(
    tmp_path: Path, encoding: str, separator: str
) -> None:
    lines = [
        "Marca,Código,Nome,Cor",
        "Açaí,007,Limão,#0A1b2C",
        ",,,",
        "Açaí,8,,#000000",
    ]
    text = "\n".join(lines).replace(",", separator)

    threads = CsvThreadCatalogReader().read(_csv(tmp_path, text, encoding))

    assert threads == [
        Thread("Açaí", "007", (10, 27, 44), color_name="Limão"),
        Thread("Açaí", "8", (0, 0, 0)),
    ]


def test_columns_come_in_any_order_and_a_repeated_code_counts_once(
    tmp_path: Path,
) -> None:
    text = "cor,codigo,marca\n#010203,5,Fio\n#040506,05,fio\n#040506,5,Outra\n"

    threads = CsvThreadCatalogReader().read(_csv(tmp_path, text))

    assert threads == [Thread("Fio", "5", (1, 2, 3)), Thread("Outra", "5", (4, 5, 6))]


def test_a_missing_column_is_told(tmp_path: Path) -> None:
    for text in ("", "Fio,5,Azul,#010203\n"):
        with pytest.raises(CatalogColumnsError):
            CsvThreadCatalogReader().read(_csv(tmp_path, text))


@pytest.mark.parametrize(
    "row", [",5,Azul,#010203", "Fio,,Azul,#010203", "Fio,5,Azul,azul", "Fio,5"]
)
def test_a_wrong_line_is_told(tmp_path: Path, row: str) -> None:
    text = f"marca,código,nome,cor\nFio,4,Azul,#010203\n{row}\n"

    with pytest.raises(CatalogRowError) as caught:
        CsvThreadCatalogReader().read(_csv(tmp_path, text))

    assert caught.value.line == 3


def test_other_files_are_left_to_the_other_readers(tmp_path: Path) -> None:
    with pytest.raises(NoColorChartError):
        CsvThreadCatalogReader().read(tmp_path / "a.pdf")
    with pytest.raises(UnreadableCatalogError):
        CsvThreadCatalogReader().read(tmp_path / "missing.csv")


def test_each_brand_replaces_only_its_own_catalog(
    tmp_path: Path, catalog: ManageThreadCatalog
) -> None:
    head = "marca,código,nome,cor\n"
    first = _csv(tmp_path, f"{head}Fio,5,,#010203\nFio,6,,#010203\n")
    assert catalog.import_catalog(first).brands == ("Fio",)

    again = catalog.import_catalog(
        _csv(tmp_path, f"{head}FIO,7,,#010203\nanchor,9,,#010203\n")
    )

    assert again.brands == ("Fio", "Anchor")
    assert catalog.brands() == ["Anchor", "DMC", "Fio"]
    names = [item.name for brand in catalog.brands() for item in catalog.threads(brand)]
    assert names == ["Anchor 9", "DMC 2", "Fio 7"]


def _row_text(page: ThreadsPage, row: int) -> str:
    item = page.table.item(row, 1)
    assert item is not None
    return item.text()


def test_an_imported_brand_becomes_one_more_tab(
    qapp: QApplication,
    tmp_path: Path,
    catalog: ManageThreadCatalog,
    database: Database,
) -> None:
    text = "marca,código,nome,cor\nFio & Cor,5,Azul,#010203\nZé,1,,#010203\n"
    answers = [_csv(tmp_path, text)]
    stash = ManageStash(SqliteStashRepository(database))
    window = MainWindow(
        thread_catalog=catalog, choose_catalog=lambda: answers[0], stash=stash
    )
    page = window.threads_page
    assert list(page.brand_buttons) == ["Anchor", "DMC"]
    assert page.tab_lines.isHidden()

    page.change_button.click()

    assert page.toast.message.text() == "2 cores de 2 marcas importadas."
    assert list(page.brand_buttons) == ["Anchor", "DMC", "Fio & Cor", "Zé"]
    assert not page.tab_lines.isHidden()
    assert page.brand == "Fio & Cor"
    assert _row_text(page, 0) == "Fio & Cor 5"
    assert "Fio & Cor" in page.summary.text()
    assert page.missing_button.isHidden() and page.project_box.isHidden()

    page.step_buttons(0)[1].click()
    assert page.skeins_text(0) == "1"
    page.brand_buttons["Anchor"].click()
    assert _row_text(page, 0) == "Anchor 1"
    assert page.skeins_text(0) == "0"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("código,cor\n1,#010203\n", "precisa ter as colunas"),
        ("marca,código,nome,cor\nFio,1,,azul\n", "A linha 2 do arquivo"),
        ("marca,código,nome,cor\n", "Não encontrei um catálogo"),
    ],
)
def test_a_refused_file_changes_nothing(
    qapp: QApplication,
    tmp_path: Path,
    catalog: ManageThreadCatalog,
    text: str,
    message: str,
) -> None:
    path = _csv(tmp_path, text)
    window = MainWindow(thread_catalog=catalog, choose_catalog=lambda: path)
    page = window.threads_page

    page.change_button.click()

    assert message in page.toast.message.text()
    assert catalog.brands() == ["Anchor", "DMC"]
