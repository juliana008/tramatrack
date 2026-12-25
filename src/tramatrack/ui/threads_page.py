"""The "Linhas" screen: the catalog threads and the stash (RF39, RF41 to RF44)."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QColor, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.stash import MAX_STARTED, Stock
from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import SWATCH_PX, plural, swatch_icon
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.style import ACCENT_HOVER, MUTED
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

ROW_HEIGHT = 58
NARROW_ROW_HEIGHT = 76
"""Rows in a small window, with three lines below the thread."""
COLOR_WIDTH = 84
NARROW_COLOR_WIDTH = 60
"""Color column in a small window, to leave room for the thread."""
HAVE_WIDTH = 260
NARROW_HAVE_WIDTH = 240
NEED_WIDTH = 170
STATUS_WIDTH = 140
COL_COLOR, COL_THREAD, COL_HAVE, COL_NEED, COL_STATUS = range(5)
COVERED = "Tudo certo"
NOTICE_HEIGHT = 72
"""Tallest the colors left out get before they scroll."""
SUMMARY = "Quantas meadas você tem e quantas os projetos abertos vão pedir."
ALL_PROJECTS = "Todos os projetos"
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
    """Emitted when the person asks to import or change the catalog."""

    search_changed = Signal(str)
    """Emitted with the text typed in the search."""

    filter_changed = Signal()
    """Emitted when the person chooses "Todas", "Tenho" or "Falta comprar"."""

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
        self._narrow = False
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
        self._header.addLayout(titles, 1)
        header = QHBoxLayout()
        header.addStretch(1)
        self.change_button = make_button("Trocar catálogo", "quiet")
        self.change_button.clicked.connect(self.import_requested)
        header.addWidget(self.change_button, alignment=Qt.AlignmentFlag.AlignTop)
        self.all_button = make_button("Todas", "choice")
        self.owned_button = make_button("Tenho", "choice")
        self.missing_button = make_button("Falta comprar", "choice")
        group = QButtonGroup(self)
        for button in (self.all_button, self.owned_button, self.missing_button):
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
        self.search.setMaximumWidth(320)
        self.search.textChanged.connect(self.search_changed)
        self.project_box = QComboBox()
        self.project_box.setProperty("role", "status-filter")
        self.project_box.setAccessibleName("Projetos pedem")
        # A long project name does not widen the page.
        self.project_box.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.project_box.setMinimumContentsLength(18)
        self.project_box.setMaximumWidth(320)
        self.project_box.addItem(ALL_PROJECTS)
        self.project_box.currentIndexChanged.connect(self.project_changed)
        tools = QHBoxLayout()
        tools.setSpacing(12)
        tools.addWidget(self.search, 1)
        tools.addStretch(1)
        tools.addWidget(self.project_box, 1)
        layout.addLayout(tools)

        self.left_out = self._build_left_out()
        layout.addWidget(self.left_out)

        self.table = self._build_table()
        layout.addWidget(self.table, 1000)
        self.no_match = make_label("", "muted")
        layout.addWidget(self.no_match)

        self.nothing = self._build_nothing()
        layout.addWidget(self.nothing, 1000)
        layout.addStretch(1)

        self.toast = Toast(self)
        self.show_catalog([], [])
        self.show_found([])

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

    def show_to_buy(self, to_buy: Sequence[int]) -> None:
        """Fill the "Situação" column.

        Args:
            to_buy: Skeins to buy of each thread, in the order of the table.
        """
        self._to_buy = list(to_buy)
        for row in range(len(self._to_buy)):
            self._write_row(row)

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
        # Without room for the last columns, they go below the thread.
        asked, to_buy = self._needs[row], self._to_buy[row]
        name, need, status = (
            self.table.item(row, column)
            for column in (COL_THREAD, COL_NEED, COL_STATUS)
        )
        assert name is not None and need is not None and status is not None
        need.setText(plural(asked, "meada", "meadas"))
        text = f"Comprar {to_buy}" if to_buy else COVERED
        status.setText(text)
        status.setForeground(QColor(ACCENT_HOVER if to_buy else MUTED))
        font = status.font()
        font.setBold(bool(to_buy))
        status.setFont(font)
        thread = self._threads[row].name
        name.setText(f"{thread}\npedem {asked}\n{text}" if self._narrow else thread)

    def show_left_out(self, text: str) -> None:
        """Warn about the colors that are not counted.

        Args:
            text: The warning, or empty to hide it.
        """
        self.left_out_text.setText(text)
        self.left_out.setVisible(bool(text))
        self._fit_left_out()

    def _fit_left_out(self) -> None:
        # As tall as the text, up to a few lines; more than that scrolls.
        scroll = self.left_out_scroll
        height = self.left_out_text.heightForWidth(scroll.viewport().width())
        scroll.setFixedHeight(min(max(height, 0), NOTICE_HEIGHT))

    def _build_left_out(self) -> QFrame:
        notice = QFrame()
        notice.setObjectName("leftOutNotice")
        notice.setAccessibleName("Aviso de cores fora da conta")
        row = QHBoxLayout(notice)
        row.setContentsMargins(16, 10, 16, 10)
        row.setSpacing(12)
        row.addWidget(make_label("ⓘ", "note-icon"), 0, Qt.AlignmentFlag.AlignTop)
        self.left_out_text = make_label("", None)
        self.left_out_text.setWordWrap(True)
        # The names come from the person: never read them as rich text.
        self.left_out_text.setTextFormat(Qt.TextFormat.PlainText)
        self.left_out_text.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll = self.left_out_scroll = QScrollArea()
        scroll.setObjectName("leftOutScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.left_out_text)
        row.addWidget(scroll, 1)
        notice.hide()
        return notice

    def _show_last_columns(self) -> None:
        for column in (COL_NEED, COL_STATUS):
            self.table.setColumnHidden(column, self._narrow)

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

    def show_catalog(self, threads: Sequence[Thread], stocks: Sequence[Stock]) -> None:
        """Fill the table with the catalog, or show the empty state without one.

        The rows are built only when the catalog changes; searching and
        filtering only hide them, which stays quick with hundreds of colors.

        Args:
            threads: Every thread of the catalog, in order.
            stocks: What the person has of each one.
        """
        if list(threads) != self._threads:
            self._build_rows(threads)
        self._stocks = list(stocks)
        for label, stock in zip(self._counts, self._stocks, strict=True):
            label.setText(stock_text(stock))
        total = len(threads)
        for widget in (
            self.change_button,
            self.all_button,
            self.owned_button,
            self.missing_button,
            self.search,
            self.project_box,
        ):
            widget.setVisible(total > 0)
        self.summary.setVisible(total > 0 and not self._narrow)
        self.nothing.setVisible(total == 0)

    def show_stock(self, thread: Thread, stock: Stock) -> None:
        """Update the skeins of one thread.

        Args:
            thread: A thread of the table.
            stock: What the person has of it now.
        """
        row = self._threads.index(thread)
        self._stocks[row] = stock
        self._counts[row].setText(stock_text(stock))

    def show_found(self, found: Sequence[Thread], empty: str = "") -> None:
        """Show only the rows of the threads found.

        Args:
            found: Threads that match the search and the filter.
            empty: Why the filter alone leaves nothing, or empty when the
                search is the reason.
        """
        wanted = set(found)
        for row, thread in enumerate(self._threads):
            self.table.setRowHidden(row, thread not in wanted)
        self.table.setVisible(bool(found))
        self.no_match.setText(empty or "Nenhuma linha com esse código.")
        self.no_match.setVisible(bool(self._threads) and not found)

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
        self._counts = []
        self.table.setRowCount(0)
        self.table.setRowCount(len(self._threads))
        for row, thread in enumerate(self._threads):
            self.table.setItem(
                row, COL_COLOR, QTableWidgetItem(swatch_icon(thread.rgb), "")
            )
            name = QTableWidgetItem(thread.name)
            font = name.font()
            font.setBold(True)
            name.setFont(font)
            self.table.setItem(row, COL_THREAD, name)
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
        side = 12 if narrow else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self.table.horizontalHeader().resizeSection(
            COL_COLOR, NARROW_COLOR_WIDTH if narrow else COLOR_WIDTH
        )
        self.table.horizontalHeader().resizeSection(
            COL_HAVE, NARROW_HAVE_WIDTH if narrow else HAVE_WIDTH
        )
        if narrow != self._narrow:
            self._narrow = narrow
            self._header.setDirection(
                QBoxLayout.Direction.TopToBottom
                if narrow
                else QBoxLayout.Direction.LeftToRight
            )
            self.summary.setVisible(bool(self._threads) and not narrow)
            self._show_last_columns()
            self.table.verticalHeader().setDefaultSectionSize(
                NARROW_ROW_HEIGHT if narrow else ROW_HEIGHT
            )
            for row in range(len(self._threads)):
                self._write_row(row)
        self._fit_left_out()
        self.toast.reposition()

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(0, 5)
        table.setObjectName("colorTable")
        table.setAccessibleName("Linhas do catálogo")
        table.setHorizontalHeaderLabels(
            ["COR", "LINHA", "TENHO", "PROJETOS PEDEM", "SITUAÇÃO"]
        )
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = table.horizontalHeader()
        header.setSectionResizeMode(COL_COLOR, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_THREAD, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(COL_COLOR, COLOR_WIDTH)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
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
        table.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        table.setShowGrid(False)
        table.setWordWrap(False)
        table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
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
        explanation = make_label(
            "Importe o PDF do catálogo com a cartela Anchor Mouliné para ver\n"
            "todas as cores. As cores lidas ficam só neste computador.",
            "muted",
        )
        explanation.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        for widget in (
            make_label("Nenhum catálogo ainda", "heading"),
            explanation,
            self.import_button,
        ):
            layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return nothing
