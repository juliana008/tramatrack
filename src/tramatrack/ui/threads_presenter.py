"""Connects the "Linhas" screen to the thread catalog use cases (RF39)."""

import sqlite3
from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from tramatrack.application.ports import NoColorChartError, UnreadableCatalogError
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.ui.color_step import plural
from tramatrack.ui.threads_page import ThreadsPage
from tramatrack.ui.widgets import wait_cursor

NO_CHART = (
    "Não encontrei a cartela de cores Anchor Mouliné neste PDF.\n"
    "Escolha o catálogo que mostra as cores com os códigos ao lado."
)
UNREADABLE = (
    "Não consegui abrir este arquivo.\n"
    "Ele pode estar danificado, protegido por senha ou não ser um PDF."
)
NOT_SAVED = "Não foi possível salvar o catálogo."


class ThreadsPresenter:
    """Ask for the catalog, call the use cases and show the threads.

    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the page is shown.
    """

    def __init__(
        self,
        page: ThreadsPage,
        catalog: ManageThreadCatalog,
        choose_catalog: Callable[[], Path | None] | None = None,
    ) -> None:
        """Connect the page and show the saved catalog.

        Args:
            page: The "Linhas" screen.
            catalog: Use cases for the thread catalog.
            choose_catalog: Asks for the catalog to import, or returns None on
                cancel. Defaults to the system file dialog.
        """
        self._page = page
        self._catalog = catalog
        self._choose_catalog = choose_catalog or self._ask_catalog
        page.import_requested.connect(self._import)
        page.search_changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        """Show the threads that match the search."""
        self._page.show_threads(
            self._catalog.search(self._page.search.text()),
            len(self._catalog.threads()),
        )

    def _import(self) -> None:
        path = self._choose_catalog()
        if path is None:
            return
        try:
            with wait_cursor():
                count = self._catalog.import_catalog(path)
        except NoColorChartError:
            text = NO_CHART
        except UnreadableCatalogError:
            text = UNREADABLE
        except sqlite3.Error:
            text = NOT_SAVED
        else:
            text = plural(count, "cor importada.", "cores importadas.")
            self._page.search.clear()
            self.refresh()
        self._page.toast.show_message(text, can_undo=False)

    def _ask_catalog(self) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(
            self._page.window(), "Escolher catálogo", "", "Catálogo em PDF (*.pdf)"
        )
        return Path(name) if name else None
