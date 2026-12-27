"""The "Linhas" screen: the catalog threads and the stash (RF39 to RF45)."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.stash import MAX_STARTED, Stock
from tramatrack.domain.threads import ANCHOR, DMC, Thread
from tramatrack.ui.color_step import (
    NOTE_ROLE,
    SWATCH_PX,
    LineDelegate,
    plural,
    swatch_icon,
)
from tramatrack.ui.left_out_notice import LeftOutNotice
from tramatrack.ui.responsive import NARROW_PAGE, FlowLayout
from tramatrack.ui.style import ACCENT_HOVER, MUTED
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import SegmentButton, make_button, make_label

ROW_HEIGHT = 58
USERS_ROW_HEIGHT = 80
"""Rows that also name the projects that ask for the thread."""
USERS_LINE = 20
"""Room for those names in a small window."""
NARROW_ROW_HEIGHT = 76
"""Rows in a small window, with the count below the thread."""
EQUIVALENT_ROW_HEIGHT = 96
"""Rows in a small window that also write the equivalent."""
COLOR_WIDTH = 84
NARROW_COLOR_WIDTH = 60
"""Color column in a small window, to leave room for the thread."""
HAVE_WIDTH = 260
NARROW_HAVE_WIDTH = 240
NEED_WIDTH = 170
STATUS_WIDTH = 140
EQUIVALENT_WIDTH = 180
ROOM_FOR_EQUIVALENT = 1100
"""A narrower page writes the equivalent beside the code, not in a column."""
COL_COLOR, COL_THREAD, COL_EQUIVALENT, COL_HAVE, COL_NEED, COL_STATUS = range(6)
COL_NUMBER = 6
"""Position of the row in the list shown; moved to be the first column."""
NUMBER_WIDTH = 64
TABS_BESIDE_SEARCH = 2
"""With more brands than this, the tabs get lines of their own."""
TAB_TEXT_WIDTH = 160
"""Widest a brand gets in its tab, before it is cut."""
NO_EQUIVALENT = "—"
OTHER_SUMMARY = (
    "Quantas meadas {brand} você tem. A conta dos projetos é feita só em Anchor."
)
EQUIVALENTS_NOTE = (
    "Equivalências DMC são aproximadas: vêm da coluna de conversão do catálogo "
    "Anchor ou, sem ela, da cor mais próxima. Não são uma tabela oficial."
)
NOTHING_TEXT = (
    "Importe o PDF do catálogo Anchor ou DMC, ou um CSV com as colunas marca, "
    "código, nome e cor (#RRGGBB).\n"
    "As cores lidas ficam só neste computador."
)
COVERED = "Tudo certo"
NOT_ASKED = "—"
"""No open project asks for the thread."""
SUMMARY = "Quantas meadas você tem e quantas os projetos abertos vão pedir."
ALL_PROJECTS = "Todos os projetos"
SEARCH_MIN_WIDTH = 120
PROJECT_CHARS = 18
NARROW_PROJECT_CHARS = 10
"""Characters of the project name the selector always shows."""
BACK_WIDTH = 420
"""Widest the project name gets in the way back, before it is cut."""
FRACTIONS = ("", "¼", "½", "¾")
"""What is left of a started skein, by quarters."""
NO_STARTED = "nenhuma"


def stock_text(stock: Stock) -> str:
    """Write the skeins of a color, such as "2 + ½".

    Args:
        stock: What the person has of the color.

    Returns:
        The full skeins, followed by the started one when there is one.
    """
    if not stock.started:
        return str(stock.skeins)
    return f"{stock.skeins} + {FRACTIONS[stock.started]}"


class ThreadsPage(QWidget):
    """Table of threads with a search, or the empty state without a catalog.

    The page only reports what the person asked for; a presenter calls the
    use cases and refreshes it.
    """

    import_requested = Signal()
    """Emitted when the person asks to import a catalog."""

    brand_changed = Signal()
    """Emitted when the person opens the tab of another brand."""

    search_changed = Signal(str)
    """Emitted with the text typed in the search."""

    filter_changed = Signal()
    """Emitted when the person chooses "Todas", "Tenho" or "Falta comprar"."""

    shopping_requested = Signal()
    """Emitted when the person asks for the shopping list."""

    project_changed = Signal()
    """Emitted when the person chooses a project, or all of them."""

    skeins_requested = Signal(object, int)
    """Emitted with a Thread and the skeins to add, or take when negative."""

    started_requested = Signal(object, int)
    """Emitted with a Thread and the quarters of its started skein, 0 for none."""

    def __init__(self) -> None:
        """Build the page showing the empty state."""
        super().__init__()
        layout = self._layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(18)

        self._threads: list[Thread] = []
        self._counts: list[QLabel] = []
        self._stocks: list[Stock] = []
        self._needs: list[int] = []
        self._to_buy: list[int] = []
        self._users: list[str] = []
        self._users_shown = False
        self._equivalents: list[str] | None = None
        self._narrow = False
        self._inline = False
        self.back_button = make_button("", "header")
        self.back_button.hide()
        layout.addWidget(self.back_button, alignment=Qt.AlignmentFlag.AlignLeft)

        titles = QVBoxLayout()
        titles.setSpacing(6)
        self.heading = make_label("Minhas linhas", "heading")
        titles.addWidget(self.heading)
        self.summary = make_label(SUMMARY, "muted")
        self.summary.setWordWrap(True)
        titles.addWidget(self.summary)
        self._header = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        # Beside the title, so that a small window needs no line for it.
        self.shopping_button = make_button("Lista de compras", "header")
        self.shopping_button.clicked.connect(self.shopping_requested)
        top = QHBoxLayout()
        top.setSpacing(0)
        top.addLayout(titles, 1)
        top.addWidget(self.shopping_button, alignment=Qt.AlignmentFlag.AlignTop)
        self._header.addLayout(top, 1)
        self.change_button = make_button("Importar catálogo", "quiet")
        self.change_button.clicked.connect(self.import_requested)
        header = QHBoxLayout()
        header.addStretch(1)
        header.addWidget(self.change_button, alignment=Qt.AlignmentFlag.AlignTop)
        # Wide enough for the bold text of the filter chosen.
        self.all_button = SegmentButton("Todas")
        self.owned_button = SegmentButton("Tenho")
        self.missing_button = SegmentButton("Falta comprar")
        group = QButtonGroup(self)
        for button in (self.all_button, self.owned_button, self.missing_button):
            button.setProperty("role", "choice")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setCheckable(True)
            group.addButton(button)
            header.addWidget(button, alignment=Qt.AlignmentFlag.AlignTop)
            button.clicked.connect(self.filter_changed)
        self.all_button.setChecked(True)
        self._header.addLayout(header)
        layout.addLayout(self._header)

        self.search = QLineEdit()
        self.search.setProperty("role", "search")
        self.search.setPlaceholderText("Buscar pelo código")
        self.search.setAccessibleName("Buscar linha pelo código")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(SEARCH_MIN_WIDTH)
        self.search.setMaximumWidth(320)
        self.search.textChanged.connect(self.search_changed)
        self.project_box = QComboBox()
        self.project_box.setProperty("role", "status-filter")
        self.project_box.setAccessibleName("Projetos pedem")
        # A long project name does not widen the page.
        self.project_box.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.project_box.setMinimumContentsLength(PROJECT_CHARS)
        self.project_box.setMaximumWidth(320)
        self.project_box.addItem(ALL_PROJECTS)
        self.project_box.currentIndexChanged.connect(self.project_changed)
        tools = QHBoxLayout()
        tools.setSpacing(12)
        self._tools = tools
        self._tabs = QButtonGroup(self)
        self.brand_buttons: dict[str, QPushButton] = {}
        self.tab_lines = QWidget()
        self._tab_flow = FlowLayout(self.tab_lines, spacing=12)
        layout.addWidget(self.tab_lines)
        self.show_brands((ANCHOR, DMC))
        tools.addWidget(self.search, 1)
        tools.addStretch(1)
        tools.addWidget(self.project_box, 1)
        layout.addLayout(tools)

        self.left_out = LeftOutNotice(closable=True)
        self.left_out_text = self.left_out.label
        self.left_out_scroll = self.left_out.scroller
        layout.addWidget(self.left_out)

        self.table = self._build_table()
        layout.addWidget(self.table, 1000)
        self.no_match = make_label("", "muted")
        layout.addWidget(self.no_match)
        self.footer = make_label(EQUIVALENTS_NOTE, "muted")
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)

        self.nothing = self._build_nothing()
        layout.addWidget(self.nothing, 1000)
        layout.addStretch(1)

        self.toast = Toast(self)
        self.show_catalog([], [])
        self.show_found([])

    @property
    def brand(self) -> str:
        """Brand of the tab open."""
        return next(
            brand for brand, button in self.brand_buttons.items() if button.isChecked()
        )

    def show_brands(self, brands: Sequence[str]) -> None:
        """Make one tab for each brand, keeping the open one when it is there.

        Args:
            brands: The brands, Anchor included.
        """
        if list(brands) == list(self.brand_buttons):
            return
        opened = self.brand if self.brand_buttons else ANCHOR
        for button in self.brand_buttons.values():
            self._tabs.removeButton(button)
            self._tools.removeWidget(button)
            self._tab_flow.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.brand_buttons = {}
        apart = len(brands) > TABS_BESIDE_SEARCH
        for position, brand in enumerate(brands):
            # Wide enough for the bold text of the tab open.
            button = SegmentButton("")
            text = button.fontMetrics().elidedText(
                brand, Qt.TextElideMode.ElideRight, TAB_TEXT_WIDTH
            )
            # A single "&" would be taken as a keyboard shortcut.
            button.setText(text.replace("&", "&&"))
            button.setToolTip(brand if text != brand else "")
            button.setAccessibleName(brand)
            button.setProperty("role", "choice")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setCheckable(True)
            button.clicked.connect(self._open_tab)
            self._tabs.addButton(button)
            if apart:
                self._tab_flow.addWidget(button)
            else:
                self._tools.insertWidget(position, button)
            self.brand_buttons[brand] = button
        self.tab_lines.setVisible(apart)
        self.brand_buttons[opened if opened in brands else ANCHOR].setChecked(True)

    def _open_tab(self) -> None:
        # Only Anchor is counted for projects, so the others have nothing to buy.
        if self.brand != ANCHOR and self.missing_only:
            self.all_button.setChecked(True)
        self.brand_changed.emit()

    @property
    def owned_only(self) -> bool:
        """Whether "Tenho" is chosen."""
        return self.owned_button.isChecked()

    @property
    def missing_only(self) -> bool:
        """Whether "Falta comprar" is chosen."""
        return self.missing_button.isChecked()

    @property
    def project_id(self) -> int | None:
        """Identifier of the project chosen, or None for all of them."""
        data = self.project_box.currentData()
        return None if data is None else int(data)

    def show_projects(self, projects: Sequence[tuple[int, str]]) -> None:
        """Fill the project selector, keeping the choice when it is still there.

        Args:
            projects: Identifier and name of each open project.
        """
        chosen = self.project_id
        self.project_box.blockSignals(True)
        self.project_box.clear()
        self.project_box.addItem(ALL_PROJECTS)
        for identifier, name in projects:
            self.project_box.addItem(name, identifier)
        index = -1 if chosen is None else self.project_box.findData(chosen)
        self.project_box.setCurrentIndex(max(index, 0))
        self.project_box.blockSignals(False)

    def show_needs(self, needs: Sequence[int]) -> None:
        """Fill the "Projetos pedem" column.

        Args:
            needs: Skeins asked for of each thread, in the order of the table.
        """
        self._needs = list(needs)
        for row in range(len(self._needs)):
            self._write_row(row)

    def show_users(self, users: Sequence[str]) -> None:
        """Set the projects that ask for each thread (RF45).

        They are written only while "Falta comprar" is chosen.

        Args:
            users: Text naming the projects of each thread, in the order of the
                catalog; empty when none asks for it.
        """
        self._users = list(users)
        for row in range(len(self._users)):
            self._write_row(row)

    def show_to_buy(self, to_buy: Sequence[int]) -> None:
        """Fill the "Situação" column.

        Args:
            to_buy: Skeins to buy of each thread, in the order of the table.
        """
        self._to_buy = list(to_buy)
        for row in range(len(self._to_buy)):
            self._write_row(row)

    def show_equivalents(self, equivalents: Sequence[str] | None) -> None:
        """Fill the "Equivalente" column, or hide it with its note.

        Args:
            equivalents: DMC code suggested for each thread, empty when there
                is none; None to show no equivalents.
        """
        self._equivalents = None if equivalents is None else list(equivalents)
        self._show_footer()
        self._show_last_columns()
        self._size_rows()
        for row in range(len(self._threads)):
            self._write_row(row)

    def _show_footer(self) -> None:
        # A small window has no room for it: there the code carries a "≈".
        self.footer.setVisible(
            not self._narrow and self._equivalents is not None and bool(self._threads)
        )

    def show_skeins_to_buy(self, thread: Thread, skeins: int) -> None:
        """Update the "Situação" of one thread.

        Args:
            thread: A thread of the table.
            skeins: How many to buy now.
        """
        row = self._threads.index(thread)
        self._to_buy[row] = skeins
        self._write_row(row)

    def _write_row(self, row: int) -> None:
        # Without room for a column, its text goes beside or below the thread.
        asked, to_buy = self._needs[row], self._to_buy[row]
        name, equivalent, need, status = (
            self.table.item(row, column)
            for column in (COL_THREAD, COL_EQUIVALENT, COL_NEED, COL_STATUS)
        )
        assert name is not None and equivalent is not None
        assert need is not None and status is not None
        need.setText(plural(asked, "meada", "meadas") if asked else NOT_ASKED)
        text = f"Comprar {to_buy}" if to_buy else COVERED if asked else NOT_ASKED
        status.setText(text)
        status.setForeground(QColor(ACCENT_HOVER if to_buy else MUTED))
        font = status.font()
        font.setBold(bool(to_buy))
        status.setFont(font)
        code = "" if self._equivalents is None else self._equivalents[row]
        suggested = f"DMC {code}" if code else NO_EQUIVALENT
        equivalent.setText(suggested)
        thread = self._threads[row]
        title = thread.name
        if self._narrow and self.brand == ANCHOR:
            if code:
                title = f"{title}\n≈ DMC {code}"
            counted = f"pedem {asked}\n{text}" if asked else f"pedem {NOT_ASKED}"
            title = f"{title}\n{counted}"
        elif code and self._inline:
            title = f"{title} · DMC {code}"
        users = self._users[row] if self._users_shown else ""
        if self._narrow and users:
            title = f"{title}\n{users}"
        notes = "\n".join(filter(None, (thread.color_name, users)))
        name.setText(title)
        name.setData(NOTE_ROLE, "" if self._narrow else notes)
        name.setToolTip(users)

    def show_left_out(self, text: str) -> None:
        """Warn about the colors that are not counted.

        Args:
            text: The warning, or empty to hide it.
        """
        self.left_out.show_text(text)

    def _size_rows(self) -> None:
        height = ROW_HEIGHT
        if self._narrow:
            noted = self.brand == ANCHOR and self._equivalents is not None
            height = EQUIVALENT_ROW_HEIGHT if noted else NARROW_ROW_HEIGHT
            if self._users_shown:
                height += USERS_LINE
        elif self._users_shown:
            height = USERS_ROW_HEIGHT
        rows = self.table.verticalHeader()
        if rows.defaultSectionSize() != height:
            rows.setDefaultSectionSize(height)

    def _show_last_columns(self) -> None:
        # A small window leaves the room to the thread.
        self.table.setColumnHidden(COL_NUMBER, self._narrow)
        anchor = self.brand == ANCHOR
        for column in (COL_NEED, COL_STATUS):
            self.table.setColumnHidden(column, self._narrow or not anchor)
        self.table.setColumnHidden(
            COL_EQUIVALENT, self._inline or self._equivalents is None
        )

    def set_back(self, project: str | None) -> None:
        """Show the way back to the project the screen was opened from.

        Args:
            project: Name of the project, or None to hide the way back.
        """
        if project is not None:
            name = self.back_button.fontMetrics().elidedText(
                project, Qt.TextElideMode.ElideRight, BACK_WIDTH
            )
            # A single "&" would be taken as a keyboard shortcut.
            self.back_button.setText(f"‹ Voltar para {name}".replace("&", "&&"))
        self.back_button.setVisible(project is not None)

    def show_catalog(
        self,
        threads: Sequence[Thread],
        stocks: Sequence[Stock],
        other_brand: bool = False,
    ) -> None:
        """Fill the table with the catalog of the tab, or show what is missing.

        The rows are built only when the catalog changes; searching and
        filtering only hide them, which stays quick with hundreds of colors.

        Args:
            threads: Every thread of the brand of the tab, in order.
            stocks: What the person has of each one.
            other_brand: Whether another tab has a catalog.
        """
        if list(threads) != self._threads:
            self._build_rows(threads)
        self._stocks = list(stocks)
        for row, stock in enumerate(self._stocks):
            self._show_count(row, stock)
        total = len(threads)
        anchor = self.brand == ANCHOR
        imported = total > 0 or other_brand
        for widget in (self.change_button, *self.brand_buttons.values()):
            widget.setVisible(imported)
        shared: tuple[QWidget, ...] = (self.all_button, self.owned_button, self.search)
        for control in shared:
            control.setVisible(total > 0)
        counted: tuple[QWidget, ...] = (
            self.shopping_button,
            self.missing_button,
            self.project_box,
        )
        for control in counted:
            control.setVisible(total > 0 and anchor)
        self.summary.setText(
            SUMMARY if anchor else OTHER_SUMMARY.format(brand=self.brand)
        )
        self.summary.setVisible(total > 0 and not self._narrow)
        self.nothing.setVisible(not imported)

    def show_stock(self, thread: Thread, stock: Stock) -> None:
        """Update the skeins of one thread.

        Args:
            thread: A thread of the table.
            stock: What the person has of it now.
        """
        row = self._threads.index(thread)
        self._stocks[row] = stock
        self._show_count(row, stock)

    def _show_count(self, row: int, stock: Stock) -> None:
        self._counts[row].setText(stock_text(stock))
        # "−" takes full skeins only, so at zero it has nothing to take.
        self.step_buttons(row)[0].setEnabled(stock.skeins > 0)

    def show_found(self, found: Sequence[Thread], empty: str = "") -> None:
        """Show only the rows of the threads found.

        Args:
            found: Threads that match the search and the filter.
            empty: Why the filter alone leaves nothing, or empty when the
                search is the reason.
        """
        shown = self.missing_only and self.brand == ANCHOR
        if shown != self._users_shown:
            self._users_shown = shown
            self._size_rows()
            for row in range(len(self._threads)):
                self._write_row(row)
        wanted = set(found)
        position = 0
        for row, thread in enumerate(self._threads):
            self.table.setRowHidden(row, thread not in wanted)
            number = self.table.item(row, COL_NUMBER)
            if thread in wanted and number is not None:
                position += 1
                number.setText(str(position))
        self.table.setVisible(bool(found))
        if not self._threads:
            empty = f"Nenhum catálogo {self.brand} ainda. Use “Importar catálogo”."
        self.no_match.setText(empty or "Nenhuma linha com esse código.")
        # Without any catalog, the whole empty state is shown instead.
        self.no_match.setVisible(not found and self.nothing.isHidden())

    def scroll_to_top(self) -> None:
        """Go back to the first row, as after a new search."""
        self.table.scrollToTop()

    def step_buttons(self, row: int) -> tuple[QPushButton, QPushButton]:
        """Return the "−" and "+" buttons of a row.

        Args:
            row: Row of the table.

        Returns:
            The two buttons.
        """
        minus, plus, _ = self._buttons(row)
        return minus, plus

    def started_button(self, row: int) -> QPushButton:
        """Return the "Começada" button of a row.

        Args:
            row: Row of the table.

        Returns:
            The button.
        """
        return self._buttons(row)[2]

    def started_menu(self, row: int) -> QMenu:
        """Build the choices for the started skein of a row.

        Args:
            row: Row of the table.

        Returns:
            The menu, not shown yet, with the current choice checked.
        """
        thread = self._threads[row]
        menu = QMenu(self)
        menu.setAccessibleName(f"Meada começada de {thread.name}")
        for quarters in range(MAX_STARTED + 1):
            action = menu.addAction(FRACTIONS[quarters] or NO_STARTED)
            action.setCheckable(True)
            action.setChecked(quarters == self._stocks[row].started)
            action.triggered.connect(
                lambda _checked=False, q=quarters: self.started_requested.emit(
                    thread, q
                )
            )
        return menu

    def _buttons(self, row: int) -> list[QPushButton]:
        return self.table.cellWidget(row, COL_HAVE).findChildren(QPushButton)

    def _open_started_menu(self, thread: Thread) -> None:
        row = self._threads.index(thread)
        button = self.started_button(row)
        menu = self.started_menu(row)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(button.mapToGlobal(QPoint(0, button.height())))

    def skeins_text(self, row: int) -> str:
        """Return the number of skeins shown in a row.

        Args:
            row: Row of the table.

        Returns:
            The text.
        """
        return self._counts[row].text()

    def _build_rows(self, threads: Sequence[Thread]) -> None:
        self._threads = list(threads)
        self._needs = [0] * len(self._threads)
        self._to_buy = [0] * len(self._threads)
        self._users = [""] * len(self._threads)
        self._equivalents = None
        self._counts = []
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._threads))
        for row, thread in enumerate(self._threads):
            number = QTableWidgetItem(str(row + 1))
            number.setForeground(QColor(MUTED))
            self.table.setItem(row, COL_NUMBER, number)
            self.table.setItem(
                row, COL_COLOR, QTableWidgetItem(swatch_icon(thread.rgb), "")
            )
            name = QTableWidgetItem(thread.name)
            font = name.font()
            font.setBold(True)
            name.setFont(font)
            self.table.setItem(row, COL_THREAD, name)
            equivalent = QTableWidgetItem()
            equivalent.setForeground(QColor(MUTED))
            self.table.setItem(row, COL_EQUIVALENT, equivalent)
            # The item draws the line under the buttons.
            self.table.setItem(row, COL_HAVE, QTableWidgetItem())
            need = QTableWidgetItem()
            need.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, COL_NEED, need)
            status = QTableWidgetItem()
            status.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, COL_STATUS, status)
            self.table.setCellWidget(row, COL_HAVE, self._build_stepper(thread))

    def _build_stepper(self, thread: Thread) -> QWidget:
        stepper = QWidget()
        layout = QHBoxLayout(stepper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        count = make_label("0", "summary")
        count.setMinimumWidth(44)
        count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._counts.append(count)
        layout.addStretch(1)
        for text, delta, verb in (("−", -1, "Tirar"), ("+", 1, "Somar")):
            button = make_button(text, "step")
            button.setAccessibleName(f"{verb} uma meada de {thread.name}")
            button.clicked.connect(
                lambda _=False, d=delta: self.skeins_requested.emit(thread, d)
            )
            layout.addWidget(button)
            if delta < 0:
                layout.addWidget(count)
        started = make_button("Começada", "started")
        started.setAccessibleName(f"Meada começada de {thread.name}")
        started.clicked.connect(lambda: self._open_started_menu(thread))
        layout.addWidget(started)
        layout.addStretch(1)
        return stepper

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Use smaller margins in a small window and keep the notice in place.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        narrow = self.width() < NARROW_PAGE
        inline = self.width() < ROOM_FOR_EQUIVALENT
        side = 12 if narrow else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self.table.horizontalHeader().resizeSection(
            COL_COLOR, NARROW_COLOR_WIDTH if narrow else COLOR_WIDTH
        )
        self.table.horizontalHeader().resizeSection(
            COL_HAVE, NARROW_HAVE_WIDTH if narrow else HAVE_WIDTH
        )
        if narrow != self._narrow or inline != self._inline:
            self._narrow, self._inline = narrow, inline
            self._header.setDirection(
                QBoxLayout.Direction.TopToBottom
                if narrow
                else QBoxLayout.Direction.LeftToRight
            )
            self.summary.setVisible(bool(self._threads) and not narrow)
            self.project_box.setMinimumContentsLength(
                NARROW_PROJECT_CHARS if narrow else PROJECT_CHARS
            )
            self._show_footer()
            self._show_last_columns()
            self._size_rows()
            for row in range(len(self._threads)):
                self._write_row(row)
        self.left_out.fit()
        self.toast.reposition()

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(0, 7)
        table.setObjectName("colorTable")
        table.setAccessibleName("Linhas do catálogo")
        table.setHorizontalHeaderLabels(
            ["COR", "LINHA", "EQUIVALENTE", "TENHO", "PROJETOS PEDEM", "SITUAÇÃO", "Nº"]
        )
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = table.horizontalHeader()
        header.setSectionResizeMode(COL_COLOR, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_NUMBER, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_NUMBER, NUMBER_WIDTH)
        header.moveSection(header.visualIndex(COL_NUMBER), 0)
        header.setSectionResizeMode(COL_THREAD, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(COL_COLOR, COLOR_WIDTH)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        header.setSectionResizeMode(COL_EQUIVALENT, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_EQUIVALENT, EQUIVALENT_WIDTH)
        header.setSectionResizeMode(COL_HAVE, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_HAVE, HAVE_WIDTH)
        header.setSectionResizeMode(COL_NEED, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_NEED, NEED_WIDTH)
        header.setSectionResizeMode(COL_STATUS, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(COL_STATUS, STATUS_WIDTH)
        header.setStretchLastSection(False)
        for column, side in (
            (COL_HAVE, Qt.AlignmentFlag.AlignCenter),
            (COL_NEED, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            (COL_STATUS, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
        ):
            title = table.horizontalHeaderItem(column)
            assert title is not None
            title.setTextAlignment(side)
        header.setHighlightSections(False)
        table.setItemDelegateForColumn(COL_THREAD, LineDelegate(table))
        table.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Tab goes from button to button and out of the list.
        table.setTabKeyNavigation(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        return table

    def _build_nothing(self) -> QWidget:
        nothing = QWidget()
        layout = QVBoxLayout(nothing)
        layout.setSpacing(14)
        layout.addStretch(1)
        self.import_button = make_button("Importar catálogo", "primary")
        self.import_button.clicked.connect(self.import_requested)
        # The texts take the whole width, to wrap instead of being cut.
        for text, role in (
            ("Nenhum catálogo ainda", "heading"),
            (NOTHING_TEXT, "muted"),
        ):
            label = make_label(text, role)
            label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addWidget(self.import_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return nothing
