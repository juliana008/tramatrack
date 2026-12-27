"""The "Lixeira" screen (RF50), as in the approved prototype."""

from collections.abc import Mapping

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.projects import TrashedProject
from tramatrack.ui.chart_preview import ChartPreview, Thumbnail
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

SOON_DAYS = 3
"""With this many days left or fewer, the deadline is highlighted."""

HEADER_HEIGHT = 40
ROW_HEIGHT = 76
COMPACT_ROW_HEIGHT = 128
COMPACT_BUTTONS_WIDTH = 128

COLUMN_WIDTHS = (84, 0, 170, 190, 280)
"""Widths of thumbnail, name (0 takes the rest), date, deadline and buttons."""


def deleted_text(days: int) -> str:
    """Say how long ago a project was deleted.

    Args:
        days: Full days in the trash.

    Returns:
        "hoje", "há 1 dia" or "há N dias".
    """
    if days <= 0:
        return "hoje"
    return "há 1 dia" if days == 1 else f"há {days} dias"


def deadline_text(days_left: int) -> str:
    """Say when a project of the trash is deleted for good.

    Args:
        days_left: Days until it is deleted.

    Returns:
        "amanhã" or "em N dias".
    """
    return "amanhã" if days_left <= 1 else f"em {days_left} dias"


class TrashRow(QFrame):
    """One deleted project, with "Restaurar" and "Apagar agora"."""

    def __init__(
        self,
        item: TrashedProject,
        folder: str | None,
        preview: ChartPreview | None = None,
    ) -> None:
        """Build the row.

        Args:
            item: The deleted project.
            folder: Name of its folder, or None when it is in no folder.
            preview: Picture of the chart, or None without one.
        """
        super().__init__()
        self.setObjectName("trashRow")
        self.setFixedHeight(ROW_HEIGHT)
        name = item.project.name
        where = "sem pasta" if folder is None else f"pasta {folder}"

        self.thumbnail = Thumbnail(preview)
        self.thumbnail.setFixedSize(64, 40)
        thumbnail = QWidget()
        thumbnail_layout = QHBoxLayout(thumbnail)
        thumbnail_layout.setContentsMargins(0, 0, 0, 0)
        thumbnail_layout.addWidget(self.thumbnail)
        thumbnail_layout.addStretch(1)
        self.name_label = make_label(name, "trash-name")
        self.meta_label = make_label(
            f"Projeto · {where} · {item.percent_done}% concluído", "muted"
        )
        self.when_label = make_label(deleted_text(item.days_in_trash), "muted")
        self.deadline_label = make_label(
            deadline_text(item.days_left),
            "soon" if item.days_left <= SOON_DAYS else "muted",
        )
        self.restore_button = make_button("↶ Restaurar", "restore")
        self.restore_button.setAccessibleName(f"Restaurar {name}")
        self.delete_button = make_button("Apagar agora", "quiet")
        self.delete_button.setAccessibleName(f"Apagar {name} para sempre")

        title = QVBoxLayout()
        title.setSpacing(3)
        title.addStretch(1)
        title.addWidget(self.name_label)
        title.addWidget(self.meta_label)
        title.addStretch(1)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)
        buttons.addWidget(self.restore_button)
        buttons.addWidget(self.delete_button)

        self._meta = self.meta_label.text()
        self._dates = (
            f"Apagado {self.when_label.text()} · some {self.deadline_label.text()}"
        )
        self._buttons = buttons
        self.cells = _fill_columns(
            self,
            thumbnail,
            _wrap(title),
            self.when_label,
            self.deadline_label,
            _wrap(buttons),
        )

    def set_compact(self, compact: bool) -> None:
        """Drop the date columns in a small window and write them in the row.

        Args:
            compact: Whether there is little room.
        """
        _compact_columns(self.cells, compact)
        self.meta_label.setWordWrap(compact)
        self.name_label.setMinimumWidth(1 if compact else 0)
        self.meta_label.setText(
            f"{self._meta}\n{self._dates}" if compact else self._meta
        )
        self.setFixedHeight(COMPACT_ROW_HEIGHT if compact else ROW_HEIGHT)
        self._buttons.setDirection(
            QBoxLayout.Direction.TopToBottom
            if compact
            else QBoxLayout.Direction.LeftToRight
        )


class TrashPage(QWidget):
    """Table of deleted projects, or the empty state.

    The page only reports what the person asked for; a presenter calls the
    use cases and refreshes it.
    """

    restore_requested = Signal(int)
    """Emitted with the identifier of a project to restore."""

    delete_requested = Signal(int)
    """Emitted with a project identifier to delete, not yet confirmed."""

    empty_requested = Signal()
    """Emitted when the person asks to empty the trash, not yet confirmed."""

    projects_requested = Signal()
    """Emitted when the person asks to go back to Projetos."""

    def __init__(self) -> None:
        """Build the page showing the empty state."""
        super().__init__()
        layout = self._layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(20)

        titles = QVBoxLayout()
        titles.setSpacing(6)
        titles.addWidget(make_label("Lixeira", "heading"))
        explanation = make_label(
            "Itens apagados ficam aqui por 30 dias. Depois disso, somem do computador.",
            "muted",
        )
        explanation.setWordWrap(True)
        titles.addWidget(explanation)
        header = QHBoxLayout()
        header.addLayout(titles, 1)
        self.empty_button = make_button("Esvaziar lixeira")
        self.empty_button.clicked.connect(self.empty_requested)
        header.addWidget(self.empty_button, alignment=Qt.AlignmentFlag.AlignBottom)
        layout.addLayout(header)

        self.table = QFrame()
        self.table.setObjectName("trashTable")
        table_layout = QVBoxLayout(self.table)
        table_layout.setContentsMargins(1, 1, 1, 1)
        table_layout.setSpacing(0)
        columns = QFrame()
        columns.setObjectName("trashHeader")
        columns.setFixedHeight(HEADER_HEIGHT)
        self._header_cells = _fill_columns(
            columns,
            *(make_label(text) for text in ("", "NOME", "APAGADO", "SOME EM", "")),
        )
        self.compact = False
        table_layout.addWidget(columns)
        self._scroll = QScrollArea()
        self._scroll.setObjectName("trashScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        table_layout.addWidget(self._scroll)
        # The table is as tall as its rows and scrolls when they do not fit.
        layout.addWidget(self.table, 1000)

        self.nothing = QWidget()
        nothing_layout = QVBoxLayout(self.nothing)
        nothing_layout.setSpacing(10)
        nothing_layout.addStretch(1)
        self.back_button = make_button("Voltar para Projetos", "link")
        self.back_button.clicked.connect(self.projects_requested)
        for widget in (
            make_label("A lixeira está vazia", "heading"),
            make_label("Projetos apagados aparecem aqui por 30 dias.", "muted"),
            self.back_button,
        ):
            nothing_layout.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)
        nothing_layout.addStretch(1)
        layout.addWidget(self.nothing, 1000)
        layout.addStretch(1)

        self.rows: dict[int, TrashRow] = {}
        self.toast = Toast(self)
        self.show_items([], {})

    def show_items(
        self,
        items: list[TrashedProject],
        folder_names: dict[int, str],
        previews: Mapping[int, ChartPreview] | None = None,
    ) -> None:
        """Show the deleted projects, or the empty state when there are none.

        Args:
            items: Deleted projects, in order.
            folder_names: Name of each folder by identifier.
            previews: Picture of the chart by project identifier.
        """
        self.rows = {}
        host = QWidget()
        rows = QVBoxLayout(host)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        for item in items:
            project_id = item.project.id
            folder_id = item.project.folder_id
            row = TrashRow(
                item,
                None if folder_id is None else folder_names.get(folder_id),
                (previews or {}).get(project_id),
            )
            row.restore_button.clicked.connect(
                lambda _=False, i=project_id: self.restore_requested.emit(i)
            )
            row.delete_button.clicked.connect(
                lambda _=False, i=project_id: self.delete_requested.emit(i)
            )
            rows.addWidget(row)
            self.rows[project_id] = row
        rows.addStretch(1)
        self._scroll.setWidget(host)
        self._arrange()
        self.table.setVisible(bool(items))
        self.empty_button.setVisible(bool(items))
        self.nothing.setVisible(not items)

    def confirm_delete(self, name: str, photos: int = 0) -> bool:
        """Ask whether to delete a project for good.

        Args:
            name: Name of the project.
            photos: How many photos are deleted with it.

        Returns:
            True when the person chooses to delete it.
        """
        what = "O projeto, o progresso e o histórico"
        if photos:
            pictures = "a foto" if photos == 1 else f"as {photos} fotos"
            what = f"O projeto, o progresso, o histórico e {pictures}"
        return self._confirm(
            f"Apagar “{name}” para sempre?",
            f"{what} serão apagados deste computador. Isso não pode ser desfeito.",
            "Apagar para sempre",
        )

    def confirm_empty(self, count: int, photos: int = 0) -> bool:
        """Ask whether to delete for good everything in the trash.

        Args:
            count: Number of items in the trash.
            photos: How many photos are deleted with them.

        Returns:
            True when the person chooses to empty it.
        """
        what = (
            "O item será apagado" if count == 1 else f"Os {count} itens serão apagados"
        )
        if photos:
            pictures = "A foto" if photos == 1 else f"As {photos} fotos"
            whose = "dele" if count == 1 else "deles"
            end = "é apagada" if photos == 1 else "são apagadas"
            what = f"{what}. {pictures} {whose} também {end}, tudo"
        return self._confirm(
            "Esvaziar a lixeira?",
            f"{what} deste computador para sempre. Isso não pode ser desfeito.",
            "Esvaziar lixeira",
        )

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Fit the table to a small window and keep the notice at the bottom.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        compact = self.width() < NARROW_PAGE
        if compact != self.compact:
            self.compact = compact
            self._arrange()
        self.toast.reposition()

    def _arrange(self) -> None:
        side = 20 if self.compact else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        _compact_columns(self._header_cells, self.compact)
        for row in self.rows.values():
            row.set_compact(self.compact)
        height = COMPACT_ROW_HEIGHT if self.compact else ROW_HEIGHT
        self.table.setMaximumHeight(HEADER_HEIGHT + height * len(self.rows) + 4)

    def _confirm(self, title: str, text: str, action: str) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle("Lixeira")
        box.setText(title)
        box.setInformativeText(text)
        keep = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        delete = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
        delete.setProperty("role", "danger")
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() is delete


def _wrap(layout: QHBoxLayout | QVBoxLayout) -> QWidget:
    widget = QWidget()
    layout.setContentsMargins(0, 0, 0, 0)
    widget.setLayout(layout)
    return widget


def _compact_columns(cells: tuple[QWidget, ...], compact: bool) -> None:
    """Hide the date columns and narrow the buttons when there is little room."""
    _, _, when, deadline, buttons = cells
    when.setVisible(not compact)
    deadline.setVisible(not compact)
    buttons.setFixedWidth(COMPACT_BUTTONS_WIDTH if compact else COLUMN_WIDTHS[-1])
    row = cells[0].parentWidget()
    layout = None if row is None else row.layout()
    if layout is not None:
        side = 8 if compact else 20
        layout.setContentsMargins(side, 0, side, 0)


def _fill_columns(frame: QFrame, *cells: QWidget) -> tuple[QWidget, ...]:
    """Lay the cells out with the widths shared by the header and the rows."""
    layout = QHBoxLayout(frame)
    layout.setContentsMargins(20, 0, 20, 0)
    layout.setSpacing(0)
    for cell, width in zip(cells, COLUMN_WIDTHS, strict=True):
        if width:
            cell.setFixedWidth(width)
        layout.addWidget(cell, 0 if width else 1)
    return cells
