"""The "Linhas" screen: the threads of the imported catalog (RF39)."""

from collections.abc import Sequence

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import SWATCH_PX, plural, swatch_icon
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

ROW_HEIGHT = 58
COLOR_WIDTH = 84
COL_COLOR, COL_THREAD = range(2)


class ThreadsPage(QWidget):
    """Table of threads with a search, or the empty state without a catalog.

    The page only reports what the person asked for; a presenter calls the
    use cases and refreshes it.
    """

    import_requested = Signal()
    """Emitted when the person asks to import or change the catalog."""

    search_changed = Signal(str)
    """Emitted with the text typed in the search."""

    def __init__(self) -> None:
        """Build the page showing the empty state."""
        super().__init__()
        layout = self._layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(18)

        self.back_button = make_button("Voltar para o projeto", "link")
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
        self.no_match = make_label("Nenhuma linha com esse código.", "muted")
        layout.addWidget(self.no_match)

        self.nothing = self._build_nothing()
        layout.addWidget(self.nothing, 1000)
        layout.addStretch(1)

        self.toast = Toast(self)
        self.show_threads([], 0)

    def set_back_visible(self, visible: bool) -> None:
        """Show the link back to the project when opened from it.

        Args:
            visible: Whether the link back to the project is shown.
        """
        self.back_button.setVisible(visible)

    def show_threads(self, threads: Sequence[Thread], total: int) -> None:
        """Show the threads found, or the empty state without a catalog.

        Args:
            threads: The threads that match the search, in order.
            total: How many threads the catalog has.
        """
        self.table.setRowCount(len(threads))
        for row, thread in enumerate(threads):
            self.table.setItem(
                row, COL_COLOR, QTableWidgetItem(swatch_icon(thread.rgb), "")
            )
            name = QTableWidgetItem(thread.name)
            font = name.font()
            font.setBold(True)
            name.setFont(font)
            self.table.setItem(row, COL_THREAD, name)
        self.table.scrollToTop()
        self.summary.setText(plural(total, "cor no catálogo", "cores no catálogo"))
        for widget in (self.summary, self.change_button, self.search):
            widget.setVisible(total > 0)
        self.table.setVisible(bool(threads))
        self.no_match.setVisible(total > 0 and not threads)
        self.nothing.setVisible(total == 0)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Use smaller margins in a small window and keep the notice in place.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        side = 20 if self.width() < NARROW_PAGE else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self.toast.reposition()

    def _build_table(self) -> QTableWidget:
        table = QTableWidget(0, 2)
        table.setObjectName("colorTable")
        table.setAccessibleName("Linhas do catálogo")
        table.setHorizontalHeaderLabels(["COR", "LINHA"])
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = table.horizontalHeader()
        header.setSectionResizeMode(COL_COLOR, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(COL_THREAD, QHeaderView.ResizeMode.Stretch)
        header.resizeSection(COL_COLOR, COLOR_WIDTH)
        header.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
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
