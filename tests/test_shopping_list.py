"""Shopping list of one or more projects (RF45), with invented threads."""

from collections.abc import Iterator
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QApplication

from tramatrack.application.settings import ManageSettings
from tramatrack.application.shopping_list import SaveShoppingList
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.coverage import Purchase, shopping_list
from tramatrack.domain.grid import Grid
from tramatrack.domain.skeins_needed import SkeinNeed
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread, thread_key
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
from tramatrack.infrastructure.text_file_writer import Utf8TextFileWriter
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.responsive import MINIMUM_WINDOW
from tramatrack.ui.screens import Screen
from tramatrack.ui.shopping_dialog import (
    NO_PROJECTS,
    NONE_CHECKED,
    NOT_SAVED,
    NOTHING_TO_BUY,
    ShoppingDialog,
)

RED = Thread("Anchor", "00901", (180, 40, 40))
BLUE = Thread("Anchor", "00902", (40, 40, 180))
RED_KEY = thread_key(RED.brand, RED.code)
BLUE_KEY = thread_key(BLUE.brand, BLUE.code)


def test_projects_are_added_up_before_rounding_and_the_stash_taken_once() -> None:
    need = SkeinNeed({RED_KEY: Fraction(3, 2), BLUE_KEY: Fraction(1, 2)})

    assert shopping_list([need, need], [RED, BLUE], {}) == [
        Purchase(RED, 3),
        Purchase(BLUE, 1),
    ]
    stash = {RED_KEY: Stock(1, 2), BLUE_KEY: Stock(1)}
    assert shopping_list([need, need], [RED, BLUE], stash) == [Purchase(RED, 2)]
    assert shopping_list([], [RED, BLUE], {}) == []


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


def _add(database: Database, name: str, *colors: tuple[str, str]) -> int:
    """Add a project with 2,000 stitches of each color, given as name and code."""
    project = SqliteProjectRepository(database).add(name, datetime.now(UTC))
    palette = tuple(
        ChartColor(label, (1, 2, 3), label, "Anchor" if code else "", code)
        for label, code in colors
    )
    cols = 100 * len(colors)
    grid = Grid(cols, 20, (0, 0), (cols, 0), (cols, 20), (0, 20))
    row = tuple(column // 100 for column in range(cols))
    SqliteChartRepository(database).save(
        project.id, StitchChart(grid, palette, (row,) * 20)
    )
    return project.id


def _window(database: Database, target: Path | None = None) -> MainWindow:
    threads = SqliteThreadRepository(database)
    threads.replace_brands([RED, BLUE])
    settings = ManageSettings(SqliteSettingsRepository(database))
    window = MainWindow(
        settings=settings,
        thread_catalog=ManageThreadCatalog(PdfThreadCatalogReader(), threads),
        stash=ManageStash(SqliteStashRepository(database)),
        skein_counter=CountSkeinsNeeded(
            SqliteProjectRepository(database),
            SqliteChartRepository(database),
            SqliteProgressRepository(database),
            settings.default_fabric_setup,
        ),
        list_saver=SaveShoppingList(Utf8TextFileWriter()),
        choose_list_target=lambda _name: target,
    )
    window.show_screen(Screen.THREADS)
    return window


def _open(window: MainWindow) -> ShoppingDialog:
    window.threads_page.shopping_button.click()
    presenter = window._threads_presenter
    assert presenter is not None and presenter.shopping_dialog is not None
    return presenter.shopping_dialog


def _lines(dialog: ShoppingDialog) -> list[str]:
    return [dialog.list.item(row).text() for row in range(dialog.list.count())]


def _check(dialog: ShoppingDialog, name: str, checked: bool) -> None:
    (item,) = dialog.projects.findItems(name, Qt.MatchFlag.MatchExactly)
    item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)


def test_the_list_follows_the_checked_projects_and_is_copied_and_saved(
    qapp: QApplication, database: Database, tmp_path: Path
) -> None:
    _add(database, "Flores", ("Vermelho", "901"), ("Verde", ""))
    _add(database, "Barco", ("Vermelho", "901"), ("Azul", "902"))
    target = tmp_path / "lista.txt"
    dialog = _open(_window(database, target))

    assert _lines(dialog) == ["Anchor 00901: 3 meadas", "Anchor 00902: 2 meadas"]
    assert dialog.total.text() == "Total: 5 meadas"
    warning = "1 cor sem linha de um catálogo não entra na conta: Flores (Verde)"
    assert dialog.left_out.label.text() == warning

    dialog.copy_button.click()
    text = QGuiApplication.clipboard().text()
    assert text.startswith("Lista de compras de linhas\nProjetos: ")
    assert "\n\n- Anchor 00901: 3 meadas\n- Anchor 00902: 2 meadas\n\n" in text
    assert text.endswith(f"Total: 5 meadas\n\nAtenção: {warning}\n")
    assert dialog.status.text() == "Lista copiada."

    dialog.save_button.click()
    assert target.read_text(encoding="utf-8") == text
    assert dialog.status.text() == "Lista salva em lista.txt."

    _check(dialog, "Flores", False)
    assert _lines(dialog) == ["Anchor 00901: 2 meadas", "Anchor 00902: 2 meadas"]
    assert dialog.left_out.isHidden()
    assert dialog.status.text() == ""
    assert "Flores" not in dialog.text()

    _check(dialog, "Barco", False)
    assert dialog.message.text() == NONE_CHECKED
    assert not dialog.copy_button.isEnabled()
    assert not dialog.save_button.isEnabled()
    dialog.reject()


def test_the_project_chosen_on_the_screen_is_the_one_checked(
    qapp: QApplication, database: Database, tmp_path: Path
) -> None:
    _add(database, "Flores", ("Vermelho", "901"))
    boat = _add(database, "Barco", ("Azul", "902"))
    window = _window(database, tmp_path / "missing" / "lista.txt")
    box = window.threads_page.project_box
    box.setCurrentIndex(box.findData(boat))
    dialog = _open(window)

    assert _lines(dialog) == ["Anchor 00902: 2 meadas"]
    dialog.save_button.click()
    assert dialog.status.text() == NOT_SAVED
    dialog.reject()


def test_the_window_says_when_there_is_nothing_to_list(
    qapp: QApplication, database: Database
) -> None:
    dialog = _open(_window(database))
    assert dialog.message.text() == NO_PROJECTS
    assert not dialog.copy_button.isEnabled()
    dialog.reject()

    _add(database, "Flores", ("Vermelho", "901"))
    stash = ManageStash(SqliteStashRepository(database))
    stash.add_skeins(RED, 2)
    dialog = _open(_window(database))
    assert dialog.message.text() == NOTHING_TO_BUY
    assert dialog.list.isHidden()
    assert not dialog.copy_button.isEnabled()
    dialog.reject()


def test_the_button_fits_a_small_window(qapp: QApplication, database: Database) -> None:
    window = _window(database)
    window.show()
    window.resize(MINIMUM_WINDOW)
    qapp.processEvents()
    page = window.threads_page

    assert window.width() == MINIMUM_WINDOW.width()
    button = page.shopping_button.geometry()
    assert button.right() < page.width()
    # Beside the title, without a line of its own.
    assert button.top() < page.change_button.geometry().top()
    dialog = _open(window)
    assert dialog.minimumSizeHint().height() <= MINIMUM_WINDOW.height()
    dialog.reject()
    window.close()
