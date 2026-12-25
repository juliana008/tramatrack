"""Skeins in the stash (RF41), with invented threads."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.stash import (
    MAX_SKEINS,
    InvalidStockError,
    Stock,
    owned_threads,
    stock_of,
)
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.threads_page import ThreadsPage

RED = Thread("Anchor", "00901", (180, 40, 40))
BLUE = Thread("Anchor", "00902", (40, 40, 180))
GREEN = Thread("Anchor", "00913", (40, 180, 40))


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def stash(database: Database) -> ManageStash:
    return ManageStash(SqliteStashRepository(database))


def _window(database: Database, stash: ManageStash) -> MainWindow:
    threads = SqliteThreadRepository(database)
    threads.replace_all([RED, BLUE, GREEN])
    catalog = ManageThreadCatalog(PdfThreadCatalogReader(), threads)
    return MainWindow(thread_catalog=catalog, stash=stash)


def _shown(page: ThreadsPage) -> list[tuple[str, str]]:
    """Return the thread and skeins of the rows that are not hidden."""
    rows = []
    for row in range(page.table.rowCount()):
        item = page.table.item(row, 1)
        if item is not None and not page.table.isRowHidden(row):
            rows.append((item.text(), page.skeins_text(row)))
    return rows


def test_a_stock_stays_within_its_limits() -> None:
    assert Stock(2).add(-5) == Stock()
    assert Stock(MAX_SKEINS).add(1) == Stock(MAX_SKEINS)
    for skeins in (-1, MAX_SKEINS + 1):
        with pytest.raises(InvalidStockError):
            Stock(skeins)


def test_stock_is_found_however_the_code_is_written() -> None:
    stash = {("anchor", "901"): Stock(2)}

    assert stock_of(stash, RED) == Stock(2)
    assert stock_of(stash, BLUE) == Stock()
    assert owned_threads([BLUE, RED], stash) == [RED]


def test_the_stash_is_saved_and_survives_another_catalog(
    database: Database, stash: ManageStash
) -> None:
    threads = SqliteThreadRepository(database)
    threads.replace_all([RED, BLUE])
    stash.add_skeins(RED, 1)
    stash.add_skeins(RED, 1)
    stash.add_skeins(BLUE, 1)
    stash.add_skeins(BLUE, -1)

    threads.replace_all([GREEN])

    assert ManageStash(SqliteStashRepository(database)).stash() == {
        ("anchor", "901"): Stock(2)
    }


def test_the_screen_counts_skeins_and_filters_the_ones_owned(
    qapp: QApplication, database: Database, stash: ManageStash
) -> None:
    window = _window(database, stash)
    page = window.threads_page

    page.owned_button.click()
    assert page.table.isHidden()
    assert page.no_match.text() == "Nenhuma linha com meadas ainda."

    page.all_button.click()
    minus, plus = page.step_buttons(0)
    assert plus.accessibleName() == "Somar uma meada de Anchor 00901"
    minus.click()
    plus.click()
    plus.click()
    page.step_buttons(2)[1].click()
    assert _shown(page) == [
        ("Anchor 00901", "2"),
        ("Anchor 00902", "0"),
        ("Anchor 00913", "1"),
    ]

    page.owned_button.click()
    assert _shown(page) == [("Anchor 00901", "2"), ("Anchor 00913", "1")]
    page.search.setText("913")
    assert _shown(page) == [("Anchor 00913", "1")]
    page.search.setText("902")
    assert page.no_match.text() == "Nenhuma linha com esse código."
    page.search.clear()
    page.step_buttons(2)[0].click()
    assert _shown(page) == [("Anchor 00901", "2")]

    again = _window(database, stash)
    assert again.threads_page.skeins_text(0) == "2"


def test_a_skein_that_cannot_be_saved_is_told(
    qapp: QApplication, tmp_path: Path, database: Database, stash: ManageStash
) -> None:
    window = _window(database, stash)
    page = window.threads_page
    database.close()

    page.step_buttons(0)[1].click()

    assert page.toast.message.text() == "Não foi possível salvar as meadas."
    assert page.skeins_text(0) == "0"


def test_the_way_back_names_the_project(
    qapp: QApplication, database: Database, stash: ManageStash
) -> None:
    window = _window(database, stash)
    window.show_screen(Screen.PROJECT)
    window.project_page.title_label.setText("Flores & folhas")

    window.project_page.threads_button.click()

    assert window.threads_page.back_button.text() == "‹ Voltar para Flores && folhas"
