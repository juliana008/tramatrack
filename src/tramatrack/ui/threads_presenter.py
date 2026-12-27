"""Connects the "Linhas" screen to the catalog and stash use cases."""

import sqlite3
from collections.abc import Callable, Sequence
from contextlib import suppress
from functools import partial
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from tramatrack.application.ports import (
    CatalogBrandError,
    CatalogColumnsError,
    CatalogRowError,
    NoColorChartError,
    UnreadableCatalogError,
)
from tramatrack.application.settings import ManageSettings
from tramatrack.application.shopping_list import SaveShoppingList
from tramatrack.application.skeins_needed import CountSkeinsNeeded, ProjectNeed
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.coverage import (
    Purchase,
    colors_left_out,
    shopping_list,
    skeins_to_buy,
)
from tramatrack.domain.skeins_needed import skeins_of_thread
from tramatrack.domain.stash import Stash, Stock, owned_threads, stock_of
from tramatrack.domain.threads import (
    Thread,
    ThreadKey,
    search_threads,
    thread_key,
)
from tramatrack.ui.brand_dialogs import BrandNameDialog
from tramatrack.ui.color_step import plural
from tramatrack.ui.shopping_dialog import ShoppingDialog
from tramatrack.ui.threads_page import ThreadsPage
from tramatrack.ui.widgets import wait_cursor

NO_CHART = (
    "Não encontrei um catálogo de cores neste arquivo.\n"
    "Escolha o catálogo Anchor ou DMC, um PDF com uma tabela de código, nome e cor, "
    "ou um CSV."
)
UNREADABLE = (
    "Não consegui abrir este arquivo.\n"
    "Ele pode estar danificado, protegido por senha ou não ser um PDF nem um CSV."
)
MISSING_COLUMNS = (
    "A primeira linha do CSV precisa ter as colunas marca, código, nome e cor.\n"
    "Nada foi importado."
)
BAD_ROW = (
    "A linha {line} do arquivo está sem marca, sem código ou sem cor no formato "
    "#RRGGBB.\nNada foi importado."
)
NOT_SAVED = "Não foi possível salvar o catálogo."
STOCK_NOT_SAVED = "Não foi possível salvar as meadas."
NONE_OWNED = "Nenhuma linha com meadas ainda."
NONE_IN_PROJECT = "Nenhuma linha {brand} neste projeto."
NONE_MISSING = "Nada falta comprar de {brand}."


def left_out_text(projects: Sequence[tuple[str, Sequence[str]]]) -> str:
    """Write the warning about the colors that are not counted.

    Args:
        projects: Name of each project and the names of its colors left out.

    Returns:
        The warning, or an empty text when every color is counted.
    """
    listed = [(name, colors) for name, colors in projects if colors]
    if not listed:
        return ""
    count = sum(len(colors) for _, colors in listed)
    colors_text = plural(
        count,
        "cor sem linha de um catálogo não entra",
        "cores sem linha de um catálogo não entram",
    )
    names = "; ".join(f"{name} ({', '.join(colors)})" for name, colors in listed)
    return f"{colors_text} na conta: {names}"


def _users_text(projects: Sequence[ProjectNeed], thread: ThreadKey) -> str:
    """Name the projects that ask for a thread, with the skeins of each."""
    asked = (
        (item.project.name, skeins_of_thread([item.need], thread)) for item in projects
    )
    return " · ".join(f"{name} ({skeins})" for name, skeins in asked if skeins)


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
        stash: ManageStash | None = None,
        skein_counter: CountSkeinsNeeded | None = None,
        list_saver: SaveShoppingList | None = None,
        choose_list_target: Callable[[str], Path | None] | None = None,
        equivalent_brand: Callable[[], str] = lambda: "",
        settings: ManageSettings | None = None,
    ) -> None:
        """Connect the page and show the saved catalog.

        Args:
            page: The "Linhas" screen.
            catalog: Use cases for the thread catalog.
            choose_catalog: Asks for the catalog to import, or returns None on
                cancel. Defaults to the system file dialog.
            stash: Use cases for the skeins. Without them nothing is counted.
            skein_counter: Counts the skeins the open projects ask for.
                Without it none is shown. The charts are only read by
                refresh, not here, so the app does not start slower.
            list_saver: Saves the shopping list. Without it the list can only
                be copied.
            choose_list_target: Asks where to save the shopping list. Defaults
                to the system file dialog.
            equivalent_brand: Gives the brand of the equivalents to show, or
                an empty text for none.
            settings: Remembers the closed warning. Without them it is only
                remembered until the app is closed.
        """
        self._page = page
        self._catalog = catalog
        self._choose_catalog = choose_catalog or self._ask_catalog
        self._stash = stash
        self._skein_counter = skein_counter
        self._list_saver = list_saver
        self._choose_list_target = choose_list_target
        self._equivalent_brand = equivalent_brand
        self._settings = settings
        self._dismissed: set[tuple[int, str]] = (
            set() if settings is None else settings.dismissed_left_out()
        )
        self._warned: set[tuple[int, str]] = set()
        self.shopping_dialog: ShoppingDialog | None = None
        self._needs: list[ProjectNeed] = []
        self._threads: list[Thread] = []
        self._stock: Stash = {}
        self._asked: list[int] = []
        page.import_requested.connect(self._import)
        page.search_changed.connect(self._search)
        page.filter_changed.connect(self._search)
        page.brand_changed.connect(self._open_tab)
        page.project_changed.connect(self._choose_project)
        page.shopping_requested.connect(self._open_shopping_list)
        page.skeins_requested.connect(self._add_skeins)
        page.started_requested.connect(self._set_started)
        page.left_out.close_requested.connect(self._dismiss_left_out)
        self.open_main_tab()

    def refresh(self) -> None:
        """Show the catalog, the stash and the projects as saved now."""
        self._needs = [] if self._skein_counter is None else self._skein_counter.run()
        self._page.show_projects(
            [(item.project.id, item.project.name) for item in self._needs]
        )
        self._show_catalog()

    def open_main_tab(self) -> None:
        """Show the threads of the main brand."""
        self._page.show_brands(self._catalog.brands())
        self._page.open_tab(self._catalog.main_brand())
        self._show_catalog()

    def _show_catalog(self) -> None:
        brands = self._catalog.brands()
        self._page.show_brands(brands)
        brand = self._page.brand
        self._threads = self._catalog.threads(brand)
        self._stock = {} if self._stash is None else self._stash.stash()
        self._page.show_catalog(
            self._threads,
            [stock_of(self._stock, thread) for thread in self._threads],
            other_brand=any(self._catalog.threads(item) for item in brands),
        )
        self._show_equivalents()
        self._show_needs()
        self._filter()

    def _show_equivalents(self) -> None:
        brand = self._equivalent_brand()
        if self._page.brand != self._catalog.main_brand() or not brand:
            self._page.show_equivalents(None)
            return
        equivalent = self._catalog.equivalents(brand)
        self._page.show_equivalents(
            [equivalent(thread.brand, thread.code) for thread in self._threads], brand
        )

    def _open_tab(self) -> None:
        with wait_cursor():
            self._show_catalog()
        self._page.scroll_to_top()

    def _show_needs(self) -> None:
        chosen = self._page.project_id
        projects = [
            item for item in self._needs if chosen is None or item.project.id == chosen
        ]
        needs = [item.need for item in projects]
        self._asked = [
            skeins_of_thread(needs, thread_key(thread.brand, thread.code))
            for thread in self._threads
        ]
        self._page.show_needs(self._asked)
        self._page.show_users(
            [
                _users_text(projects, thread_key(thread.brand, thread.code))
                for thread in self._threads
            ]
        )
        self._page.show_to_buy(
            [
                skeins_to_buy(asked, stock_of(self._stock, thread))
                for thread, asked in zip(self._threads, self._asked, strict=True)
            ]
        )
        # Without a catalog there is no count to leave colors out of.
        self._warned = set()
        if self._threads:
            threads = self._catalog.all_threads()
            self._warned = {
                (item.project.id, name)
                for item in projects
                for name in colors_left_out(item.colors, threads)
            }
        # A closed warning only comes back for a color it did not have.
        self._page.show_left_out(
            "" if self._warned <= self._dismissed else self._left_out_warning(projects)
        )

    def _dismiss_left_out(self) -> None:
        self._dismissed |= self._warned
        self._page.show_left_out("")
        if self._settings is not None:
            # Not saved: it stays closed until the app is closed.
            with suppress(sqlite3.Error):
                self._settings.dismiss_left_out(self._warned)

    def _left_out_warning(self, projects: Sequence[ProjectNeed]) -> str:
        threads = self._catalog.all_threads()
        return left_out_text(
            [
                (item.project.name, colors_left_out(item.colors, threads))
                for item in projects
            ]
        )

    def _open_shopping_list(self) -> None:
        chosen = self._page.project_id
        everyone = {item.project.id for item in self._needs}
        dialog = ShoppingDialog(
            [(item.project.id, item.project.name) for item in self._needs],
            everyone if chosen is None else {chosen},
            self._count_shopping,
            None if self._list_saver is None else self._list_saver.run,
            self._choose_list_target,
            self._page.window(),
        )
        self.shopping_dialog = dialog
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _count_shopping(self, ids: set[int]) -> tuple[list[Purchase], str]:
        projects = [item for item in self._needs if item.project.id in ids]
        purchases = shopping_list(
            [item.need for item in projects], self._catalog.all_threads(), self._stock
        )
        return purchases, self._left_out_warning(projects)

    def _choose_project(self) -> None:
        self._show_needs()
        self._filter()
        self._page.scroll_to_top()

    def _search(self) -> None:
        self._filter()
        self._page.scroll_to_top()

    def _filter(self) -> None:
        listed = self._listed_threads()
        found = search_threads(listed, self._page.search.text())
        brand = self._page.brand
        none_listed = bool(self._threads) and not listed
        empty = NONE_IN_PROJECT.format(brand=brand) if none_listed else ""
        if self._page.owned_only:
            if not owned_threads(listed, self._stock):
                empty = NONE_OWNED
            found = owned_threads(found, self._stock)
        elif self._page.missing_only:
            missing = self._missing_threads()
            if not missing:
                empty = NONE_MISSING.format(brand=brand)
            found = [thread for thread in found if thread in missing]
        self._page.show_found(found, empty)

    def _listed_threads(self) -> list[Thread]:
        """Return the threads of the tab, or only those of the project chosen."""
        chosen = self._page.project_id
        if chosen is None:
            return self._threads
        used = next(item.threads for item in self._needs if item.project.id == chosen)
        return [
            thread
            for thread in self._threads
            if thread_key(thread.brand, thread.code) in used
        ]

    def _missing_threads(self) -> set[Thread]:
        return {
            thread
            for thread, asked in zip(self._threads, self._asked, strict=True)
            if skeins_to_buy(asked, stock_of(self._stock, thread))
        }

    def _add_skeins(self, thread: Thread, skeins: int) -> None:
        if self._stash is not None:
            self._change_stock(thread, partial(self._stash.add_skeins, thread, skeins))

    def _set_started(self, thread: Thread, quarters: int) -> None:
        if self._stash is not None:
            change = partial(self._stash.set_started, thread, quarters)
            self._change_stock(thread, change)

    def _change_stock(self, thread: Thread, change: Callable[[], Stock]) -> None:
        assert self._stash is not None
        try:
            stock = change()
            self._stock = self._stash.stash()
        except sqlite3.Error:
            self._page.toast.show_message(STOCK_NOT_SAVED, can_undo=False)
            return
        self._page.show_stock(thread, stock)
        asked = self._asked[self._threads.index(thread)]
        self._page.show_skeins_to_buy(thread, skeins_to_buy(asked, stock))
        self._filter()

    def _import(self) -> None:
        path = self._choose_catalog()
        if path is None:
            return
        try:
            try:
                with wait_cursor():
                    imported = self._catalog.import_catalog(path)
            except CatalogBrandError:
                dialog = BrandNameDialog(self._page.window())
                accepted = dialog.exec() == BrandNameDialog.DialogCode.Accepted
                given = dialog.name if accepted else ""
                dialog.deleteLater()
                if not given:
                    return
                with wait_cursor():
                    imported = self._catalog.import_catalog(path, given)
        except NoColorChartError:
            text = NO_CHART
        except UnreadableCatalogError:
            text = UNREADABLE
        except CatalogColumnsError:
            text = MISSING_COLUMNS
        except CatalogRowError as error:
            text = BAD_ROW.format(line=error.line)
        except sqlite3.Error:
            text = NOT_SAVED
        else:
            brand, *others = imported.brands
            text = plural(
                imported.count,
                f"cor {brand} importada.",
                f"cores {brand} importadas.",
            )
            if others:
                text = (
                    f"{imported.count} cores de {len(imported.brands)} marcas "
                    "importadas."
                )
            self._page.show_brands(self._catalog.brands())
            self._page.open_tab(brand)
            self._page.search.clear()
            self.refresh()
        self._page.toast.show_message(text, can_undo=False)

    def _ask_catalog(self) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(
            self._page.window(),
            "Escolher catálogo",
            "",
            "Catálogo em PDF ou CSV (*.pdf *.csv)",
        )
        return Path(name) if name else None
