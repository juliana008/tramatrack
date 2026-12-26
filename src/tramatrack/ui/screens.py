"""Screens of the approved prototype, still without functionality."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

from PySide6.QtCore import QEvent, QMimeData, QObject, Qt, Signal
from PySide6.QtGui import (
    QDragEnterEvent,
    QDropEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.projects import ProjectSummary
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import Sensitivity
from tramatrack.domain.fabric_setup import DEFAULT_FABRIC_SETUP, FabricSetup
from tramatrack.domain.grid import Grid
from tramatrack.domain.grid_size_hint import GridSizeHint
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.project import DesignerCredit, ProjectStatus
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.view_state import DEFAULT_FABRIC, ViewState
from tramatrack.ui.chart_preview import ChartPreview, Thumbnail
from tramatrack.ui.chart_view import FABRICS, ChartView, ViewMode, hover_text
from tramatrack.ui.color_cards import ColorCards
from tramatrack.ui.color_step import ColorStep, plural
from tramatrack.ui.fabric_chooser import FabricChooser, FabricDialog
from tramatrack.ui.folder_column import FolderColumn
from tramatrack.ui.grid_preview import GridPreview
from tramatrack.ui.project_card import ProjectCard
from tramatrack.ui.responsive import NARROW_PAGE, CurrentPageStack, WrappingRow
from tramatrack.ui.session_popup import SessionPopup, session_text
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import SegmentButton, make_button, make_label

STATUS_FILTERS: tuple[tuple[str, ProjectStatus | None], ...] = (
    ("Todas", None),
    ("Em andamento", ProjectStatus.IN_PROGRESS),
    ("Pausado", ProjectStatus.PAUSED),
    ("Concluído", ProjectStatus.COMPLETED),
)
"""Choices of the "Situação" selector, with the status each one keeps."""

MAX_GRID_SIDE = 500
"""Largest number of columns or rows the person may type."""


NEW_FOLDER_ITEM = "+ Nova pasta…"
_NEW_FOLDER = "new-folder"


NEXT_TEXT = "Próximo ponto que falta"
NO_PROJECT_NAME = "Digite um nome para o projeto."


class Screen(StrEnum):
    """Every screen the main window can show."""

    PROJECTS = "projects"
    THREADS = "threads"
    TRASH = "trash"
    SETTINGS = "settings"
    HELP = "help"
    IMPORT = "import"
    PROJECT = "project"
    HISTORY = "history"


class _Page(QWidget):
    """Base page with the prototype's margins and a heading."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.page_layout = QVBoxLayout(self)
        self.page_layout.setContentsMargins(40, 32, 40, 32)
        self.page_layout.setSpacing(28)
        self.heading = make_label(title, "heading")

    def finish(self) -> None:
        """Push the page content to the top."""
        self.page_layout.addStretch(1)


class DropArea(QFrame):
    """Frame that takes one file dragged from the computer."""

    file_dropped = Signal(Path)
    """Emitted with the file the person dropped."""

    def __init__(self) -> None:
        """Build a frame that accepts drops."""
        super().__init__()
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 (Qt name)
        """Accept the drag of a single local file.

        Args:
            event: The drag event.
        """
        if _dragged_file(event.mimeData()) is not None:
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 (Qt name)
        """Tell which file was dropped.

        Args:
            event: The drop event.
        """
        path = _dragged_file(event.mimeData())
        if path is not None:
            event.acceptProposedAction()
            self.file_dropped.emit(path)


def _dragged_file(data: QMimeData) -> Path | None:
    """Return the one local file being dragged, or None for anything else."""
    urls = data.urls()
    if len(urls) != 1 or not urls[0].isLocalFile():
        return None
    path = Path(urls[0].toLocalFile())
    return path if path.is_file() else None


class ProjectsPage(_Page):
    """Project list with the folder column and the cards.

    While there are no projects and no folders it shows the first-run empty
    state, with the button to choose a file.
    """

    CARD_MIN_WIDTH = 260
    """A card is never narrower than this, unless only one fits."""

    CARD_SPACING = 24

    open_requested = Signal(int)
    """Emitted with a project identifier when a card is opened."""

    rename_requested = Signal(int, str)
    """Emitted with a project identifier and the name typed for it."""

    duplicate_requested = Signal(int)
    """Emitted with a project identifier to duplicate."""

    move_requested = Signal(int, object)
    """Emitted with a project identifier and a folder id, or None."""

    trash_requested = Signal(int)
    """Emitted with a project identifier to move to the trash."""

    pause_requested = Signal(int)
    """Emitted with a project identifier to pause."""

    resume_requested = Signal(int)
    """Emitted with a project identifier to resume."""

    backup_requested = Signal(int)
    """Emitted with a project identifier to export a backup of it."""

    fabric_requested = Signal(int)
    """Emitted with a project identifier to change its fabric and strands."""

    spent_requested = Signal(int)
    """Emitted with a project identifier to show its skeins spent."""

    filters_changed = Signal(str, object)
    """Emitted with the search text and a ProjectStatus, or None for all."""

    def __init__(self) -> None:
        """Build the empty state, the folder column and the card grid."""
        super().__init__("Projetos")
        header = QHBoxLayout()
        header.addWidget(self.heading)
        header.addStretch(1)
        self.import_button = make_button("+ Importar gráfico", "primary")
        header.addWidget(self.import_button)
        self.page_layout.addLayout(header)

        body = self._body = QHBoxLayout()
        body.setSpacing(32)
        self.column = FolderColumn()
        body.addWidget(self.column)
        right = QVBoxLayout()
        right.setSpacing(16)
        self.filter_bar = QWidget()
        filter_layout = QHBoxLayout(self.filter_bar)
        filter_layout.setContentsMargins(0, 0, 0, 0)
        filter_layout.setSpacing(12)
        self.search_field = QLineEdit()
        self.search_field.setPlaceholderText("Buscar projeto")
        self.search_field.setAccessibleName("Buscar projeto")
        self.search_field.setClearButtonEnabled(True)
        self.search_field.setProperty("role", "search")
        filter_layout.addWidget(self.search_field, 1)
        self.status_label = make_label("Situação", "muted")
        filter_layout.addWidget(self.status_label)
        self.status_filter = QComboBox()
        self.status_filter.setAccessibleName("Situação")
        self.status_filter.setProperty("role", "status-filter")
        for choice, _status in STATUS_FILTERS:
            self.status_filter.addItem(choice)
        filter_layout.addWidget(self.status_filter)
        right.addWidget(self.filter_bar)
        self.views = QStackedWidget()
        right.addWidget(self.views, 1)
        body.addLayout(right, 1)
        self.search_field.textChanged.connect(self._emit_filters)
        self.status_filter.currentIndexChanged.connect(self._emit_filters)
        self.page_layout.addLayout(body, 1)

        drop_area = self.drop_area = DropArea()
        drop_area.setObjectName("dropArea")
        drop_layout = QVBoxLayout(drop_area)
        drop_layout.setContentsMargins(40, 48, 40, 48)
        drop_layout.setSpacing(12)
        drop_layout.addStretch(1)
        for text, role in (
            ("Arraste o gráfico para cá", "heading"),
            ("PNG, JPG ou PDF, com uma ou várias páginas.", None),
            ("O arquivo fica só no seu computador.", "muted"),
            ("ou", "muted"),
        ):
            label = make_label(text, role)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setWordWrap(True)
            drop_layout.addWidget(label)
        self.choose_file_button = make_button("Escolher arquivo", "primary")
        drop_layout.addWidget(
            self.choose_file_button, alignment=Qt.AlignmentFlag.AlignCenter
        )
        drop_layout.addStretch(1)
        self.empty_state = drop_area
        self.views.addWidget(drop_area)

        self.nothing_here = make_label("Nenhum projeto nesta pasta.", "muted")
        self.nothing_here.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        )
        self.views.addWidget(self.nothing_here)

        not_found = QWidget()
        not_found_layout = QVBoxLayout(not_found)
        not_found_layout.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        )
        not_found_layout.setSpacing(12)
        not_found_text = make_label("Nenhum projeto encontrado.", "muted")
        not_found_layout.addWidget(
            not_found_text, alignment=Qt.AlignmentFlag.AlignHCenter
        )
        self.clear_filters_button = make_button("Limpar filtros", "link")
        self.clear_filters_button.clicked.connect(self.clear_filters)
        not_found_layout.addWidget(
            self.clear_filters_button, alignment=Qt.AlignmentFlag.AlignHCenter
        )
        self.nothing_found = not_found
        self.views.addWidget(not_found)

        self.cards_scroll = QScrollArea()
        self.cards_scroll.setWidgetResizable(True)
        self.cards_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.cards_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.cards_scroll.setObjectName("cardsScroll")
        self.views.addWidget(self.cards_scroll)
        self.cards: list[ProjectCard] = []
        self._grid: QGridLayout | None = None
        self.columns = 0
        """How many cards are side by side now."""
        self.cards_scroll.viewport().installEventFilter(self)
        self.toast = Toast(self)
        self.show_projects([], [], has_projects=False, has_folders=False)

    def ask_keep_progress(self, name: str) -> bool | None:
        """Ask whether a copy starts with the stitches already done.

        Args:
            name: Name of the project being duplicated.

        Returns:
            True to keep the progress, False to start over, or None to give up
            duplicating.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Duplicar projeto")
        box.setText(f"Duplicar “{name}”")
        box.setInformativeText(
            "A cópia deve manter o progresso atual? "
            "O histórico de sessões não é copiado."
        )
        box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        over = box.addButton("Começar do zero", QMessageBox.ButtonRole.ActionRole)
        keep = box.addButton("Manter progresso", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(keep)
        box.exec()
        clicked = box.clickedButton()
        if clicked is keep:
            return True
        return False if clicked is over else None

    def ask_fabric_setup(self, current: FabricSetup) -> FabricSetup | None:
        """Ask for the fabric and strands of a project.

        Args:
            current: What the project uses now.

        Returns:
            The choice, or None when the person gives up.
        """
        dialog = FabricDialog(current, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.chooser.setup()

    def search_text(self) -> str:
        """Return what is typed in the search field."""
        return self.search_field.text()

    def selected_status(self) -> ProjectStatus | None:
        """Return the situation chosen in the selector, or None for all."""
        return STATUS_FILTERS[self.status_filter.currentIndex()][1]

    def clear_filters(self) -> None:
        """Empty the search and choose "Todas" in the selector."""
        self.search_field.clear()
        self.status_filter.setCurrentIndex(0)

    def _emit_filters(self, *_: object) -> None:
        self.filters_changed.emit(self.search_text(), self.selected_status())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Narrow the margins in a small window and keep the notice at the bottom.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        narrow = self.width() < NARROW_PAGE
        side = 20 if narrow else 40
        self.page_layout.setContentsMargins(side, 32, side, 32)
        self.column.setFixedWidth(172 if narrow else 200)
        self.status_label.setVisible(not narrow)
        self._body.setSpacing(16 if narrow else 32)
        self.toast.reposition()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Rearrange the cards when the room for them changes.

        Args:
            watched: The widget the event is for.
            event: The event.

        Returns:
            False, so the event is handled as usual.
        """
        if event.type() == QEvent.Type.Resize:
            self._place_cards()
        return False

    def _place_cards(self) -> None:
        """Put the cards in as many columns as fit."""
        grid = self._grid
        if grid is None:
            return
        room = self.cards_scroll.viewport().width() + self.CARD_SPACING
        columns = max(1, room // (self.CARD_MIN_WIDTH + self.CARD_SPACING))
        if columns == self.columns:
            return
        self.columns = columns
        for card in self.cards:
            grid.removeWidget(card)
        for column in range(max(grid.columnCount(), columns)):
            grid.setColumnStretch(column, 1 if column < columns else 0)
        for row in range(grid.rowCount()):
            grid.setRowStretch(row, 0)
        for index, card in enumerate(self.cards):
            row, column = divmod(index, columns)
            grid.addWidget(card, row, column, Qt.AlignmentFlag.AlignTop)
        grid.setRowStretch(len(self.cards) // columns + 1, 1)

    def show_projects(
        self,
        summaries: list[ProjectSummary],
        folders: list[tuple[int, str]],
        *,
        has_projects: bool,
        has_folders: bool,
        filtered: bool = False,
        previews: Mapping[int, ChartPreview] | None = None,
    ) -> None:
        """Show the cards, or the empty state when there is nothing to show.

        Args:
            summaries: Projects to show, in order.
            folders: Identifier and name of every folder, for "Mover para pasta".
            has_projects: Whether any project exists, in any folder.
            has_folders: Whether any folder exists.
            filtered: Whether a search or a situation is limiting the list.
            previews: Picture of the chart by project identifier.
        """
        for card in self.cards:
            card.hide()
            card.deleteLater()
        self.cards = []
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(self.CARD_SPACING)
        grid.setVerticalSpacing(self.CARD_SPACING)
        for summary in summaries:
            preview = (previews or {}).get(summary.project.id)
            card = ProjectCard(summary, folders, preview)
            card.open_requested.connect(self.open_requested)
            card.rename_requested.connect(self.rename_requested)
            card.duplicate_requested.connect(self.duplicate_requested)
            card.move_requested.connect(self.move_requested)
            card.trash_requested.connect(self.trash_requested)
            card.pause_requested.connect(self.pause_requested)
            card.resume_requested.connect(self.resume_requested)
            card.backup_requested.connect(self.backup_requested)
            card.fabric_requested.connect(self.fabric_requested)
            card.spent_requested.connect(self.spent_requested)
            self.cards.append(card)
        self._grid = grid
        self.columns = 0
        self._place_cards()
        self.cards_scroll.setWidget(grid_host)

        first_run = not has_projects and not has_folders
        self.column.setVisible(not first_run)
        self.import_button.setVisible(not first_run)
        self.filter_bar.setVisible(not first_run)
        if summaries:
            self.views.setCurrentWidget(self.cards_scroll)
        elif has_projects and filtered:
            self.views.setCurrentWidget(self.nothing_found)
        elif has_projects:
            self.views.setCurrentWidget(self.nothing_here)
        else:
            self.views.setCurrentWidget(self.empty_state)


class SimplePage(_Page):
    """Page that only shows its heading for now."""

    def __init__(self, title: str) -> None:
        """Build the page.

        Args:
            title: Heading of the page.
        """
        super().__init__(title)
        self.page_layout.addWidget(self.heading)
        self.finish()


class ImportWizard(QWidget):
    """Import assistant: Arquivo, Grid, Cores and Projeto steps."""

    STEPS = ("Arquivo", "Grid", "Cores", "Projeto")
    PAGE_TITLES = ("Confira o grid", "Confira as cores encontradas", "Últimos detalhes")

    closed = Signal()
    """Emitted when the person leaves the import."""

    finished = Signal()
    """Emitted when the person creates the project."""

    choose_another = Signal()
    """Emitted when the person asks to pick a different file after an error."""

    calibrate_requested = Signal()
    """Emitted when the person asks to place the grid by hand (RF08)."""

    grid_size_changed = Signal(int, int)
    """Emitted with the columns and rows the person typed (RF07, RF58)."""

    grid_confirmed = Signal()
    """Emitted when the person leaves the Grid step for the Cores step."""

    sensitivity_changed = Signal(int)
    """Emitted with the sensitivity level the person chose for the colors."""

    merge_requested = Signal(list)
    """Emitted with the positions of the colors to join into one (RF11)."""

    split_requested = Signal(int)
    """Emitted with the position of a merged color to separate (RF11)."""

    rename_requested = Signal(int, str)
    """Emitted with the position of a color and its new name (RF11)."""

    fabric_requested = Signal(int, bool)
    """Emitted with the position of a color and whether it is fabric (RF12)."""

    symbol_requested = Signal(int, str)
    """Emitted with the position of a color and its new symbol (RF19)."""

    line_requested = Signal(int)
    """Emitted with the position of a color whose thread is to change (RF20)."""

    colors_undo_requested = Signal()
    """Emitted when the person undoes a merge or a split (RF11)."""

    review_requested = Signal()
    """Emitted when the person asks to check the cells in doubt (RF53)."""

    details_requested = Signal()
    new_folder_requested = Signal()
    """Emitted when the person picks "+ Nova pasta…" in the last step."""
    """Emitted when the person leaves the Cores step for the last step."""

    def __init__(self) -> None:
        """Build the wizard on its first page."""
        super().__init__()
        self._grid_ready = True
        self._size_hint: GridSizeHint | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 24, 40, 24)
        layout.setSpacing(24)

        self._layout = layout
        header = QHBoxLayout()
        self.wizard_title = make_label("Importar gráfico", "heading")
        header.addWidget(self.wizard_title)
        header.addSpacing(32)
        self.step_labels: list[QLabel] = []
        for index, name in enumerate(self.STEPS, start=1):
            label = make_label(f"{index} {name}", "step")
            self.step_labels.append(label)
            header.addWidget(label)
            header.addSpacing(16)
        header.addStretch(1)
        self.cancel_button = make_button("Cancelar")
        header.addWidget(self.cancel_button)
        layout.addLayout(header)

        self.pages = CurrentPageStack()
        self.error_page = self._build_error_page()
        self.pages.addWidget(self._build_grid_page())
        self.color_step = ColorStep()
        self.color_step.sensitivity_changed.connect(self.sensitivity_changed)
        self.color_step.merge_requested.connect(self.merge_requested)
        self.color_step.split_requested.connect(self.split_requested)
        self.color_step.rename_requested.connect(self.rename_requested)
        self.color_step.fabric_requested.connect(self.fabric_requested)
        self.color_step.symbol_requested.connect(self.symbol_requested)
        self.color_step.line_requested.connect(self.line_requested)
        self.color_step.undo_requested.connect(self.colors_undo_requested)
        self.color_step.review_requested.connect(self.review_requested)
        self.pages.addWidget(self.color_step)
        self.pages.addWidget(self._build_details_page())
        self._body = CurrentPageStack()
        self._body.addWidget(self.pages)
        self._body.addWidget(self.error_page)
        # What still does not fit in a small window is reached by scrolling.
        scroll = QScrollArea()
        scroll.setObjectName("importScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self._body)
        layout.addWidget(scroll, 1)

        self.footer = QWidget()
        footer = QHBoxLayout(self.footer)
        footer.setContentsMargins(0, 0, 0, 0)
        self.back_button = make_button("Voltar")
        self.next_button = make_button("Continuar", "primary")
        footer.addWidget(self.back_button)
        footer.addStretch(1)
        footer.addWidget(self.next_button)
        layout.addWidget(self.footer)

        self.back_button.clicked.connect(self._go_back)
        self.next_button.clicked.connect(self._go_next)
        self.cancel_button.clicked.connect(self._cancel)
        self.restart()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Drop the title and the wide margins in a small window.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        narrow = self.width() < NARROW_PAGE
        self.wizard_title.setVisible(not narrow)
        side = 16 if narrow else 40
        self._layout.setContentsMargins(side, 16 if narrow else 24, side, 16)

    @property
    def step(self) -> int:
        """Index of the current page: 0 for Grid, 1 for Cores, 2 for Projeto."""
        return self.pages.currentIndex()

    @property
    def showing_error(self) -> bool:
        """Whether the file error page is shown."""
        return self._body.currentWidget() is self.error_page

    def restart(self) -> None:
        """Go back to the first page, as when a new file is chosen."""
        self._body.setCurrentWidget(self.pages)
        self._grid_ready = True
        self.footer.setVisible(True)
        self.color_step.clear()
        self._show_step(0)

    def show_file_error(self, title: str, file_name: str, why: str, fix: str) -> None:
        """Show that the chosen file could not be imported.

        Args:
            title: What went wrong, in one sentence.
            file_name: Name of the file the person chose.
            why: Why it may have happened.
            fix: What the person can do.
        """
        self.error_title.setText(title)
        self.error_file.setText(file_name)
        self.error_why.setText(why)
        self.error_fix.setText(f"O que fazer: {fix}")
        self._show_step(0)
        self._body.setCurrentWidget(self.error_page)
        self.footer.setVisible(False)
        self.step_labels[0].setText(f"! {self.STEPS[0]}")
        for index, label in enumerate(self.step_labels):
            self._mark_current(label, index == 0)

    def show_grid_preview(
        self,
        chart: ChartImage,
        grid: Grid | None,
        size_hint: GridSizeHint | None = None,
        *,
        has_guess: bool = False,
    ) -> None:
        """Show the grid over the chart so the person can check it (RF09).

        Without a grid the person cannot go on until one is placed by hand.

        Args:
            chart: The imported chart.
            grid: Grid found or placed so far, or None when there is none.
            size_hint: The size the file states, to compare with the grid
                (RF58).
            has_guess: Whether a doubtful grid will be the starting point
                of "Ajustar o grid à mão".
        """
        self._size_hint = size_hint
        while self.preview_holder.count():
            item = self.preview_holder.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.grid_preview = GridPreview(chart, grid)
        self.preview_holder.addWidget(self.grid_preview, 1)
        self._grid_ready = grid is not None
        if grid is None and has_guess:
            text = (
                'Achei um grid, mas não tenho certeza dele. Use "Ajustar o grid '
                'à mão": ele já abre com o que eu achei, para você só corrigir.'
            )
        elif grid is None:
            text = (
                'Não encontrei o grid sozinho. Use "Ajustar o grid à mão" '
                "para marcar os cantos e a contagem."
            )
        else:
            text = (
                f"{grid.cols} colunas por {grid.rows} linhas, "
                f"{grid.cell_count} células. Se estiver certo, continue; "
                "se não, ajuste à mão."
            )
        self.grid_summary.setText(text)
        if grid is not None:
            self.set_size_fields(grid.cols, grid.rows)
        self._update_size_message()
        self._update_next()

    def set_size_fields(self, cols: int, rows: int) -> None:
        """Fill the Colunas and Linhas fields without telling anyone.

        Args:
            cols: Number of columns.
            rows: Number of rows.
        """
        for box, value in ((self.cols_box, cols), (self.rows_box, rows)):
            box.blockSignals(True)
            box.setValue(value)
            box.blockSignals(False)
        self._update_size_message()

    def _size_edited(self) -> None:
        self._update_size_message()
        self.grid_size_changed.emit(self.cols_box.value(), self.rows_box.value())

    def _update_size_message(self) -> None:
        """Say how the typed size compares with the one the file states."""
        hint = self._size_hint
        cols, rows = self.cols_box.value(), self.rows_box.value()
        if hint is None:
            text = ""
        elif (cols, rows) == (hint.cols, hint.rows):
            if hint.from_borders:
                text = "Igual ao que a numeração das bordas indica."
            else:
                text = f"Igual ao que o arquivo informa: “{hint.source}”."
        else:
            origin = (
                "a numeração das bordas indica"
                if hint.from_borders
                else ("o arquivo informa")
            )
            text = (
                f"{origin.capitalize()} {hint.cols} × {hint.rows}. Com "
                f"{cols} × {rows}, confira na prévia se o grid cai sobre os "
                "quadrados."
            )
        self.size_message.setText(text)
        self.size_message.setVisible(bool(text))

    def show_colors(
        self, colors: ColorList, sensitivity: Sensitivity, exact: bool = False
    ) -> None:
        """Show the colors found on the chart in the Cores step (RF10).

        Args:
            colors: The colors, in the order to show them.
            sensitivity: The sensitivity they were found with.
            exact: True when the colors were read from a vector file (RF16).
        """
        self.color_step.show_colors(colors, sensitivity, exact)

    def _build_grid_page(self) -> QWidget:
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(make_label(self.PAGE_TITLES[0], "heading"))
        self.grid_summary = make_label("", "muted")
        page_layout.addWidget(self.grid_summary)
        self.preview_holder = QVBoxLayout()
        page_layout.addLayout(self.preview_holder, 1)
        size_row = QHBoxLayout()
        size_row.addWidget(make_label("Tamanho do grid", "heading"))
        self.cols_box = self._size_spin()
        self.rows_box = self._size_spin()
        size_row.addWidget(make_label("Colunas"))
        size_row.addWidget(self.cols_box)
        size_row.addWidget(make_label("Linhas"))
        size_row.addWidget(self.rows_box)
        size_row.addStretch(1)
        page_layout.addLayout(size_row)
        self.size_message = make_label("", "muted")
        self.size_message.setVisible(False)
        page_layout.addWidget(self.size_message)
        self.calibrate_button = make_button("Ajustar o grid à mão")
        self.calibrate_button.clicked.connect(self.calibrate_requested)
        row = QHBoxLayout()
        row.addWidget(self.calibrate_button)
        row.addStretch(1)
        page_layout.addLayout(row)
        return page

    def _size_spin(self) -> QSpinBox:
        box = QSpinBox()
        box.setRange(1, MAX_GRID_SIDE)
        box.setValue(10)
        box.valueChanged.connect(self._size_edited)
        return box

    def _update_next(self) -> None:
        self.name_message.setVisible(not self.name_edit.text().strip())
        if self.step == 0:
            ready = self._grid_ready
        elif self.step == self.pages.count() - 1:
            ready = (
                bool(self.name_edit.text().strip())
                and self.fabric_chooser.setup() is not None
            )
        else:
            ready = True
        self.next_button.setEnabled(ready)

    def _build_details_page(self) -> QWidget:
        """Build the last step: the name and the folder of the project."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(make_label(self.PAGE_TITLES[2], "heading"))
        layout.addWidget(make_label("Nome do projeto"))
        self.name_edit = QLineEdit()
        self.name_edit.setAccessibleName("Nome do projeto")
        self.name_edit.setMaximumWidth(560)
        self.name_edit.textChanged.connect(self._update_next)
        layout.addWidget(self.name_edit)
        self.name_message = make_label(NO_PROJECT_NAME, "error")
        self.name_message.setVisible(False)
        layout.addWidget(self.name_message)
        layout.addWidget(make_label("Pasta"))
        self.folder_box = QComboBox()
        self.folder_box.setAccessibleName("Pasta")
        self.folder_box.setMaximumWidth(560)
        self.folder_box.activated.connect(self._folder_picked)
        self._folder_index = 0
        layout.addWidget(self.folder_box)
        self.fabric_chooser = FabricChooser()
        self.fabric_chooser.changed.connect(self._update_next)
        layout.addWidget(self.fabric_chooser)
        self.estimate = make_label("", "estimate")
        self.estimate.setWordWrap(True)
        self.estimate.setMaximumWidth(560)
        layout.addWidget(self.estimate)
        layout.addWidget(make_label("Prévia do bordado"))
        self.details_preview = Thumbnail()
        self.details_preview.setMaximumWidth(400)
        layout.addWidget(self.details_preview)
        layout.addStretch(1)
        return page

    def show_project_details(
        self,
        name: str,
        folders: list[tuple[int | None, str]],
        folder_id: int | None,
        fabric_setup: FabricSetup = DEFAULT_FABRIC_SETUP,
    ) -> None:
        """Fill the last step with a suggested name and the folders to choose.

        Args:
            name: Name suggested for the project, such as the file name.
            folders: Folders to choose from, as identifier and name. None is
                the identifier of "Sem pasta".
            folder_id: Folder selected at first, or None for none.
            fabric_setup: Fabric and strands marked at first.
        """
        self.fabric_chooser.set_setup(fabric_setup)
        self.name_edit.setText(name)
        self.show_folders(folders, folder_id)
        self._update_next()

    def show_estimate(self, skeins: int) -> None:
        """Tell about how many skeins the project will use (RF43).

        Args:
            skeins: Skeins of all the colors together.
        """
        self.estimate.setText(
            "Com essas escolhas, o projeto deve usar cerca de "
            f"<b>{plural(skeins, 'meada', 'meadas')}</b> no total. "
            "A conta por cor aparece em Linhas."
        )

    def show_folders(
        self, folders: list[tuple[int | None, str]], folder_id: int | None
    ) -> None:
        """Fill the folder list of the last step, keeping the name typed.

        Args:
            folders: Folders to choose from, as identifier and name.
            folder_id: Folder selected, or None.
        """
        self.folder_box.clear()
        for identifier, label in folders:
            self.folder_box.addItem(label, identifier)
        self.folder_box.addItem(NEW_FOLDER_ITEM, _NEW_FOLDER)
        index = self.folder_box.findData(folder_id)
        self._folder_index = max(index, 0)
        self.folder_box.setCurrentIndex(self._folder_index)

    def _folder_picked(self, index: int) -> None:
        if self.folder_box.itemData(index) != _NEW_FOLDER:
            self._folder_index = index
            return
        # The item is an action, not a folder: go back to the folder chosen.
        self.folder_box.setCurrentIndex(self._folder_index)
        self.new_folder_requested.emit()

    @property
    def project_name(self) -> str:
        """Name typed for the new project."""
        return self.name_edit.text()

    @property
    def project_folder_id(self) -> int | None:
        """Folder chosen for the new project, or None for no folder."""
        data = self.folder_box.currentData()
        return None if data is None else int(data)

    def _build_error_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.error_title = make_label("", "heading")
        self.error_file = make_label("")
        self.error_why = make_label("")
        self.error_fix = make_label("")
        for label in (self.error_why, self.error_fix):
            label.setWordWrap(True)
        layout.addStretch(1)
        for label in (
            self.error_title,
            self.error_file,
            self.error_why,
            self.error_fix,
        ):
            layout.addWidget(label)
        self.choose_other_button = make_button("Escolher outro arquivo", "primary")
        layout.addWidget(self.choose_other_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)
        self.choose_other_button.clicked.connect(self.choose_another)
        return page

    def confirm_cancel(self) -> bool:
        """Ask whether to leave the import.

        Returns:
            True when the person chooses to leave.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Importar gráfico")
        box.setText("Sair da importação?")
        box.setInformativeText(
            "O que você já conferiu neste gráfico será perdido. "
            "O arquivo original continua no seu computador."
        )
        stay = box.addButton("Continuar importando", QMessageBox.ButtonRole.RejectRole)
        leave = box.addButton("Sair", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(stay)
        box.exec()
        return box.clickedButton() is leave

    def confirm_mixed_merge(
        self, threads: tuple[str, ...], name: str, thread: str
    ) -> bool:
        """Ask whether to join colors that have different threads.

        Args:
            threads: The different threads of the colors.
            name: Name of the color that stays, the first of the list.
            thread: Its thread, or an empty text when it has none.

        Returns:
            True when the person chooses to join them anyway.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Importar gráfico")
        # The names come from the person: never read them as rich text.
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Essas cores têm códigos diferentes")
        kept = f"“{name}” ({thread})" if thread else f"“{name}”"
        box.setInformativeText(
            f"Você marcou {', '.join(threads)}. "
            f"Juntar faz todos esses pontos virarem {kept}."
        )
        keep = box.addButton("Não juntar", QMessageBox.ButtonRole.RejectRole)
        join = box.addButton("Juntar mesmo assim", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.exec()
        return box.clickedButton() is join

    def _show_step(self, step: int) -> None:
        self.pages.setCurrentIndex(step)
        last = step == self.pages.count() - 1
        self.next_button.setText("Criar projeto" if last else "Continuar")
        self._update_next()
        for index, label in enumerate(self.step_labels):
            # The file step (index 0) is always done once the wizard is open.
            page_index = index - 1
            done = page_index < step
            name = self.STEPS[index]
            label.setText(f"✓ {name}" if done else f"{index + 1} {name}")
            self._mark_current(label, page_index == step)

    @staticmethod
    def _mark_current(label: QLabel, current: bool) -> None:
        label.setProperty("current", current)
        label.style().unpolish(label)
        label.style().polish(label)

    def _go_back(self) -> None:
        if self.step == 0:
            self._cancel()
        else:
            self._show_step(self.step - 1)

    def _go_next(self) -> None:
        if self.step == self.pages.count() - 1:
            self.finished.emit()
            return
        if self.step == 0:
            self.grid_confirmed.emit()
        elif self.step == 1:
            self.details_requested.emit()
        self._show_step(self.step + 1)

    def _cancel(self) -> None:
        # A file that failed to open left nothing to lose.
        if self.showing_error or self.confirm_cancel():
            self.closed.emit()


class ProjectPage(QWidget):
    """Embroider screen of one project (docs/ui/embroider-screen.md).

    A header on top, the chart in the middle with the side panel on its
    right, and a footer that tells what is under the pointer.
    """

    HINTS = (
        "Clique ou arraste: marcar ponto a ponto · Shift + arrastar: marcar "
        "área · Ctrl + Shift + arrastar: desmarcar área · Roda do mouse: zoom · "
        "Botão direito: mover · Setas e Espaço: marcar pelo teclado · P: próximo "
        "ponto que falta · 0: gráfico inteiro · Esc: todas as cores"
    )
    """Second line of the footer."""

    def __init__(self) -> None:
        """Build the header, the chart, the side panel and the footer."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.chart_view = ChartView()
        self.chart_view.hovered.connect(self._show_hovered)
        self.color_cards = ColorCards()
        self.chart_view.marked.connect(self.color_cards.refresh)
        self.chart_view.marked.connect(self._show_percent)
        self.chart_view.marked.connect(self._update_undo_buttons)
        self.color_cards.active_changed.connect(self.chart_view.set_active_color)
        body.addWidget(self.chart_view, 1)
        body.addWidget(self._build_side_panel())
        layout.addLayout(body, 1)
        layout.addWidget(self._build_footer())

        self.undo_button.clicked.connect(self.chart_view.undo)
        self.redo_button.clicked.connect(self.chart_view.redo)
        self.undo_shortcut = self._shortcut("Ctrl+Z")
        self.undo_shortcut.activated.connect(self.chart_view.undo)
        self.redo_shortcut = self._shortcut("Ctrl+Y")
        self.redo_shortcut.activated.connect(self.chart_view.redo)
        self._update_undo_buttons()

    def _shortcut(self, keys: str) -> QShortcut:
        """Create a shortcut that works wherever the focus is on this screen."""
        shortcut = QShortcut(QKeySequence(keys), self)
        shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        return shortcut

    def _build_header(self) -> QFrame:
        left = QWidget()
        row = QHBoxLayout(left)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        self.projects_button = make_button("‹ Projetos", "back")
        row.addWidget(self.projects_button)
        title = QVBoxLayout()
        title.setSpacing(0)
        title.addStretch(1)
        self.title_label = make_label("Projeto", "project-name")
        self.credit_label = make_label("", "credit")
        self.credit_label.setVisible(False)
        title.addWidget(self.title_label)
        title.addWidget(self.credit_label)
        title.addStretch(1)
        row.addLayout(title)
        row.addWidget(self._build_view_modes())
        right = QWidget()
        actions = QHBoxLayout(right)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(8)
        self.credit_button = make_button("Designer e fonte", "header")
        self.history_button = make_button("Histórico", "header")
        self.threads_button = make_button("Linhas", "header")
        self.spent_button = make_button("Meadas", "header")
        self.spent_button.setToolTip("Meadas gastas neste projeto")
        for button in (
            self.credit_button,
            self.history_button,
            self.threads_button,
            self.spent_button,
        ):
            actions.addWidget(button)
        self.undo_button = _icon_button("↶", "Desfazer", "Ctrl+Z")
        self.redo_button = _icon_button("↷", "Refazer", "Ctrl+Y")
        actions.addWidget(self.undo_button)
        actions.addWidget(self.redo_button)
        self.header = WrappingRow(left, right)
        self.header.setObjectName("projectHeader")
        return self.header

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Give the chart more room in a small window.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        self.side_panel.setFixedWidth(264 if self.width() < NARROW_PAGE else 320)

    def _update_undo_buttons(self) -> None:
        """Enable "Desfazer" and "Refazer" only when there is a step for them."""
        progress = self.chart_view.progress
        self.undo_button.setEnabled(progress is not None and progress.can_undo)
        self.redo_button.setEnabled(progress is not None and progress.can_redo)

    def _build_view_modes(self) -> QFrame:
        """Segmented control "Original | Símbolos | Cor + símbolo"."""
        box = QFrame()
        box.setAccessibleName("Modo de visualização")
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.mode_buttons: dict[ViewMode, QPushButton] = {}
        group = QButtonGroup(box)
        group.setExclusive(True)
        for mode, text in (
            (ViewMode.ORIGINAL, "Original"),
            (ViewMode.SYMBOLS, "Símbolos"),
            (ViewMode.COLOR_SYMBOLS, "Cor + símbolo"),
        ):
            button = SegmentButton(text)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setProperty("role", "segment")
            button.setCheckable(True)
            button.setChecked(mode is ViewMode.COLOR_SYMBOLS)
            group.addButton(button)
            button.clicked.connect(lambda _=False, m=mode: self.set_view_mode(m))
            row.addWidget(button)
            self.mode_buttons[mode] = button
        return box

    def set_view_mode(self, mode: ViewMode) -> None:
        """Change how the chart is drawn and select its button.

        Args:
            mode: The new view mode.
        """
        self.chart_view.set_view_mode(mode)
        self.mode_buttons[mode].setChecked(True)

    def _build_side_panel(self) -> QFrame:
        panel = self.side_panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setFixedWidth(320)
        column = QVBoxLayout(panel)
        column.setContentsMargins(20, 20, 20, 16)
        column.setSpacing(10)
        self.next_missing_button = _panel_button(NEXT_TEXT, "P")
        self.next_missing_button.clicked.connect(self.go_to_next_missing)
        self.color_cards.active_changed.connect(self._name_next_button)
        column.addWidget(self.next_missing_button)
        self.fit_button = _panel_button("Ver o gráfico inteiro", "0", show_key=False)
        self.fit_button.clicked.connect(self.chart_view.fit)
        column.addWidget(self.fit_button)
        column.addLayout(self._build_fabrics())
        column.addWidget(self.color_cards, 1)
        return panel

    def _build_fabrics(self) -> QHBoxLayout:
        """One button for each fabric color, painted with it."""
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(make_label("Tecido", "summary"))
        row.addStretch(1)
        group = QButtonGroup(self)
        self.fabric_buttons: dict[str, QPushButton] = {}
        for name, (label, color) in FABRICS.items():
            button = make_button("")
            button.setCheckable(True)
            button.setAccessibleName(f"Tecido {label.lower()}")
            button.setToolTip(label)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 1px solid #C9BBA4;"
                " border-radius: 8px; min-width: 32px; max-width: 32px;"
                " min-height: 32px; max-height: 32px; padding: 0; }"
                " QPushButton:checked { border: 3px solid #2E2A26; }"
            )
            button.clicked.connect(lambda _=False, n=name: self.set_fabric(n))
            group.addButton(button)
            row.addWidget(button)
            self.fabric_buttons[name] = button
        self.fabric_buttons[DEFAULT_FABRIC].setChecked(True)
        return row

    def set_fabric(self, name: str) -> None:
        """Change the color of the fabric and select its button.

        Args:
            name: One of FABRICS; an unknown one is the default.
        """
        self.chart_view.set_fabric(name)
        self.fabric_buttons[self.chart_view.fabric].setChecked(True)

    def _build_footer(self) -> QFrame:
        footer = QFrame()
        footer.setObjectName("projectFooter")
        footer.setMinimumHeight(64)
        column = QVBoxLayout(footer)
        column.setContentsMargins(20, 8, 20, 8)
        column.setSpacing(4)
        line = QHBoxLayout()
        line.setContentsMargins(0, 0, 0, 0)
        self.hover_label = make_label(hover_text(None, None), "footer")
        self.hover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.percent_label = make_label("", "footer")
        self.percent_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.saved_label = make_label("", "hint")
        self.saved_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.hover_label.setWordWrap(True)
        line.addLayout(self._build_session(), 1)
        line.addWidget(self.hover_label, 3)
        line.addWidget(self.percent_label, 1)
        line.addWidget(self.saved_label, 1)
        column.addLayout(line)
        hints = make_label(self.HINTS, "hint")
        hints.setWordWrap(True)
        hints.setAlignment(Qt.AlignmentFlag.AlignCenter)
        column.addWidget(hints)
        return footer

    def _build_session(self) -> QHBoxLayout:
        """Pause button and current session, on the left of the footer."""
        row = QHBoxLayout()
        row.setSpacing(10)
        self.pause_button = make_button("Pausar", "session")
        self.session_button = make_button("", "session-text")
        self.session_button.setToolTip("Ver os pontos de cada cor")
        self.session_button.clicked.connect(self._show_session_stitches)
        self.session_popup: SessionPopup | None = None
        self._session_stitches: Mapping[int, int] = {}
        self.paused_label = make_label("Sessão pausada", "footer")
        row.addWidget(self.pause_button)
        row.addWidget(self.session_button)
        row.addWidget(self.paused_label)
        row.addStretch(1)
        self.show_session(None)
        return row

    def show_session(
        self,
        running: bool | None,
        duration: timedelta = timedelta(),
        stitches: Mapping[int, int] | None = None,
    ) -> None:
        """Show the current session and whether it is running or paused.

        Args:
            running: Whether the time is running, or None without a session,
                which hides everything.
            duration: Time embroidering, without the pauses.
            stitches: Stitches of the session by color index.
        """
        self._session_stitches = dict(stitches or {})
        self.session_button.setVisible(running is not None)
        self.session_button.setText(
            session_text(duration, sum(self._session_stitches.values()))
        )
        self.pause_button.setVisible(running is not None)
        self.pause_button.setText("Retomar" if running is False else "Pausar")
        self.paused_label.setVisible(running is False)

    def _show_session_stitches(self) -> None:
        """Open the list of the stitches of each color above the footer text."""
        chart = self.chart_view.chart
        if chart is None:
            return
        if self.session_popup is not None:
            self.session_popup.deleteLater()
        self.session_popup = SessionPopup(chart.colors, self._session_stitches, self)
        self.session_popup.popup_above(self.session_button)

    def show_chart(
        self,
        chart: StitchChart | None,
        progress: StitchProgress | None = None,
        view: ViewState | None = None,
    ) -> None:
        """Show the chart of the project, ready for the keys.

        Args:
            chart: The saved chart, or None when the project has none.
            progress: The stitches done, or None for nothing done.
            view: Where the person left the chart; None shows it whole in the
                default mode.
        """
        self.chart_view.set_chart(chart, progress)
        self.color_cards.set_chart(chart, self.chart_view.progress)
        if chart is not None:
            self._restore_view(view)
        self._name_next_button()
        self.saved_label.setText("")
        self._show_percent()
        self._update_undo_buttons()
        self.chart_view.setFocus()

    def show_thread(self, chart: StitchChart, index: int) -> None:
        """Show the new thread of a color, keeping zoom and marking as they are.

        Args:
            chart: The chart with the thread changed.
            index: Index of the color.
        """
        self.chart_view.replace_chart(chart)
        self.color_cards.show_color(index, chart.colors[index])

    def view_state(self) -> ViewState:
        """Return how the chart is shown now, to reopen it the same way."""
        col, row = self.chart_view.center_cell
        return ViewState(
            self.chart_view.view_mode.value,
            self.chart_view.fitted,
            self.chart_view.cell_size,
            col,
            row,
            self.chart_view.active_color,
            self.chart_view.fabric,
        )

    def _restore_view(self, view: ViewState | None) -> None:
        """Bring back the mode, active color, zoom and position saved."""
        modes = {mode.value: mode for mode in ViewMode}
        mode = ViewMode.COLOR_SYMBOLS if view is None else modes.get(view.mode)
        self.set_view_mode(mode or ViewMode.COLOR_SYMBOLS)
        self.set_fabric(DEFAULT_FABRIC if view is None else view.fabric)
        if view is None:
            self.color_cards.set_active(None)
            return
        self.color_cards.set_active(view.active_color)
        self.chart_view.restore_view(
            view.fitted, view.cell_size, view.center_col, view.center_row
        )

    def ask_leave_completed(self, name: str, total: int) -> bool:
        """Tell that the project is finished and ask where to go.

        Args:
            name: Project name.
            total: Number of stitches of the chart.

        Returns:
            True to go back to Projetos, False to stay on the chart.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Projeto concluído")
        box.setText(f"Parabéns! Você concluiu “{name}”.")
        box.setInformativeText(f"Os {total} pontos do gráfico foram marcados.")
        stay = box.addButton("Continuar no projeto", QMessageBox.ButtonRole.RejectRole)
        leave = box.addButton(
            "Voltar para a tela principal", QMessageBox.ButtonRole.AcceptRole
        )
        box.setDefaultButton(leave)
        box.setEscapeButton(stay)
        box.exec()
        return box.clickedButton() is leave

    def show_saved(self, saved_at: datetime | None) -> None:
        """Tell when the last change was saved, or that it could not be.

        Args:
            saved_at: The moment of the save, or None when saving failed.
        """
        self.saved_label.setText(
            "Não foi possível salvar"
            if saved_at is None
            else f"Salvo às {saved_at.astimezone():%H:%M}"
        )

    def _show_percent(self) -> None:
        """Show the share of the whole chart that is done in the footer."""
        progress = self.chart_view.progress
        self.percent_label.setText(
            "" if progress is None else f"{progress.count_all().percent}% concluído"
        )

    def _show_hovered(self, cell: tuple[int, int] | None) -> None:
        self.hover_label.setText(hover_text(self.chart_view.chart, cell))

    def go_to_next_missing(self) -> None:
        """Show the next stitch to do and tell where it is, in the footer."""
        chart = self.chart_view.chart
        if chart is None:
            return
        cell = self.chart_view.go_to_next_missing()
        if cell is None:
            only = "" if self.chart_view.active_color is None else " desta cor"
            self.hover_label.setText(f"Não falta nenhum ponto{only}.")
            return
        row, col = cell
        color = chart.colors[chart.cells[row][col]]
        self.hover_label.setText(
            f"Próximo que falta: linha {row + 1}, coluna {col + 1} · "
            f"{color.symbol} {color.name}"
        )

    def _name_next_button(self) -> None:
        chart, active = self.chart_view.chart, self.chart_view.active_color
        text = NEXT_TEXT
        if chart is not None and active is not None:
            text = f"{NEXT_TEXT} ({chart.colors[active].name.lower()})"
        button = self.next_missing_button
        button.setAccessibleName(text)
        button.setToolTip(f"{text} (tecla P)")
        label = button.findChild(QLabel)
        if label is not None:
            label.setText(text)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        """P shows the next stitch to do, 0 the whole chart and Esc all colors.

        They work wherever the focus is.

        While an area is being selected, Esc cancels only the area.

        Args:
            event: The key event.
        """
        if event.key() == Qt.Key.Key_P:
            self.go_to_next_missing()
            event.accept()
            return
        if event.key() == Qt.Key.Key_0:
            self.chart_view.fit()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            if self.chart_view.selecting_area:
                self.chart_view.cancel_area()
            else:
                self.color_cards.set_active(None)
            event.accept()
            return
        super().keyPressEvent(event)

    def show_project(self, name: str, credit: DesignerCredit) -> None:
        """Show the project name and, when informed, the designer credit.

        Args:
            name: Project name.
            credit: Designer credit. Nothing is shown when it is empty.
        """
        self.title_label.setText(name)
        self.credit_label.setText(credit_line(credit))
        self.credit_label.setVisible(not credit.is_empty)


def _icon_button(icon: str, text: str, keys: str) -> QPushButton:
    """Create a 44 x 40 header button that shows only an icon.

    Args:
        icon: The character drawn on the button.
        text: What the button does, read by screen readers.
        keys: The shortcut that does the same.

    Returns:
        The new button.
    """
    button = make_button(icon, "icon")
    button.setFixedSize(44, 40)
    button.setAccessibleName(text)
    button.setToolTip(f"{text} ({keys})")
    return button


def _panel_button(text: str, key: str, show_key: bool = True) -> QPushButton:
    """Create a side panel button with its key shown on the right.

    Args:
        text: What the button does.
        key: The key that does the same.
        show_key: Whether to write the key on the button; it is always in the
            tooltip.

    Returns:
        The new button.
    """
    button = make_button("", "panel")
    button.setAccessibleName(text)
    button.setToolTip(f"{text} (tecla {key})")
    row = QHBoxLayout(button)
    row.setContentsMargins(12, 0, 12, 0)
    row.setSpacing(10)
    for label_text, role in ((text, None), (key, "key")):
        if role == "key" and not show_key:
            continue
        label = make_label(label_text, role)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setWordWrap(role is None)
        row.addWidget(label, 1 if role is None else 0)
    return button


def credit_line(credit: DesignerCredit) -> str:
    """Return the credit as one line, such as "Designer: Ana · Fonte: Loja X".

    Args:
        credit: Designer credit.

    Returns:
        The line, or an empty text when nothing is informed.
    """
    parts = []
    if credit.name:
        parts.append(f"Designer: {credit.name}")
    if credit.source:
        parts.append(f"Fonte: {credit.source}")
    return " · ".join(parts)
