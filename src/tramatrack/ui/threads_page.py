"""The "Linhas" screen: the catalog threads and the stash (RF39, RF41, RF42)."""

from collections.abc import Sequence

from PySide6.QtCore import QPoint, QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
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
from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import SWATCH_PX, plural, swatch_icon
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

ROW_HEIGHT = 58
COLOR_WIDTH = 84
NARROW_COLOR_WIDTH = 60
"""Color column in a small window, to leave room for the thread."""
HAVE_WIDTH = 260
COL_COLOR, COL_THREAD, COL_HAVE = range(3)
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
    """Emitted when the person chooses "Todas" or "Tenho"."""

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
        self.back_button = make_button("", "header")
        self.back_button.hide()
        layout.addWidget(self.back_button, alignment=Qt.AlignmentFlag.AlignLeft)

        titles = QVBoxLayout()
        titles.setSpacing(6)
        self.heading = make_label("Minhas linhas", "heading")
        titles.addWidget(self.heading)
        self.summary = make_label("", "muted")
        titles.addWidget(self.summary)
        header = QHBoxLayout()
        header.addLayout(titles, 1)
        self.change_button = make_button("Trocar catálogo", "quiet")
        self.change_button.clicked.connect(self.import_requested)
        header.addWidget(self.change_button, alignment=Qt.AlignmentFlag.AlignTop)
        self.all_button = make_button("Todas", "choice")
        self.owned_button = make_button("Tenho", "choice")
        group = QButtonGroup(self)
        for button in (self.all_button, self.owned_button):
            button.setCheckable(True)
            group.addButton(button)
            header.addWidget(button, alignment=Qt.AlignmentFlag.AlignTop)
            button.clicked.connect(self.filter_changed)
        self.all_button.setChecked(True)
        layout.addLayout(header)

        self.search = QLineEdit()
        self.search.setProperty("role", "search")
        self.search.setPlaceholderText("Buscar pelo código")
        self.search.setAccessibleName("Buscar linha pelo código")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(320)
        self.search.textChanged.connect(self.search_changed)
        layout.addWidget(self.search)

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
        self.summary.setText(plural(total, "cor no catálogo", "cores no catálogo"))
        for widget in (
            self.summary,
            self.change_button,
            self.all_button,
            self.owned_button,
            self.search,
        ):
            widget.setVisible(total > 0)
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

    def show_found(self, found: Sequence[Thread], *, none_owned: bool = False) -> None:
        """Show only the rows of the threads found.

        Args:
            found: Threads that match the search and the filter.
            none_owned: Whether "Tenho" is chosen and there are no skeins.
        """
        wanted = set(found)
        for row, thread in enumerate(self._threads):
            self.table.setRowHidden(row, thread not in wanted)
        self.table.setVisible(bool(found))
        self.no_match.setText(
            "Nenhuma linha com meadas ainda."
            if none_owned
            else "Nenhuma linha com esse código."
        )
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
            self.table.setCellWidget(row, COL_HAVE, self._build_stepper(thread))

    def _build_stepper(self, thread: Thread) -> QWidget:
        stepper = QWidget()
        layout = QHBoxLayout(stepper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        count = make_label("0", "summary")
        count.setMinimumWidth(52)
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
        side = 20 if narrow else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self.table.horizontalHeader().resizeSection(
            COL_COLOR, NARROW_COLOR_WIDTH if narrow else COLOR_WIDTH
        )
        self.toast.reposition()

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(0, 3)
        table.setObjectName("colorTable")
        table.setAccessibleName("Linhas do catálogo")
        table.setHorizontalHeaderLabels(["COR", "LINHA", "TENHO"])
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
        title = table.horizontalHeaderItem(COL_HAVE)
        assert title is not None
        title.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setHighlightSections(False)
        table.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        table.setShowGrid(False)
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
