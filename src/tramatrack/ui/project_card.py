"""Card of one project in the Projetos list (RF03)."""

from datetime import datetime

from PySide6.QtCore import QPoint, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QMenu,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from tramatrack.application.projects import ProjectSummary
from tramatrack.domain.project import ProjectStatus
from tramatrack.ui.folder_column import RENAME_HINT, NameEditor
from tramatrack.ui.style import BORDER, SIDEBAR
from tramatrack.ui.widgets import make_button, make_label

NO_FOLDER = "Sem pasta"
MOVE_TO_FOLDER = "Mover para pasta"
THUMBNAIL_COLUMNS = 16
THUMBNAIL_ROWS = 10


def describe_last_access(
    opened: bool, moment: datetime, now: datetime | None = None
) -> str:
    """Say when a project was last opened, as shown on its card.

    Args:
        opened: False if the project was never opened; the text then says
            when it was created.
        moment: The last access, or the creation for a project never opened.
        now: The current moment; defaults to the clock.

    Returns:
        For example "aberto hoje", "aberto ontem", "há 5 dias" or "criado hoje".
    """
    today = (now or datetime.now().astimezone()).astimezone().date()
    days = (today - moment.astimezone().date()).days
    verb = "aberto" if opened else "criado"
    if days <= 0:
        return f"{verb} hoje"
    if days == 1:
        return f"{verb} ontem"
    return f"há {days} dias" if opened else f"criado há {days} dias"


class Thumbnail(QWidget):
    """Neutral stand-in for the chart preview: an empty stitching grid."""

    def __init__(self) -> None:
        """Build the placeholder."""
        super().__init__()
        self.setAccessibleName("")
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt name)
        """Keep the 16 by 10 proportion of the prototype."""
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt name)
        """Return the height for a width.

        Args:
            width: Width of the thumbnail.

        Returns:
            Height that keeps the 16 by 10 proportion.
        """
        return width * THUMBNAIL_ROWS // THUMBNAIL_COLUMNS

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Return a small default size."""
        return QSize(160, 100)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Draw a pale fabric with grid lines.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(SIDEBAR))
        painter.setPen(QColor(BORDER))
        width, height = self.width(), self.height()
        for column in range(1, THUMBNAIL_COLUMNS):
            x = column * width // THUMBNAIL_COLUMNS
            painter.drawLine(x, 0, x, height)
        for row in range(1, THUMBNAIL_ROWS):
            y = row * height // THUMBNAIL_ROWS
            painter.drawLine(0, y, width, y)
        painter.end()
        del event


class ProjectCard(QFrame):
    """Card with thumbnail, name, "⋯" menu, percentage and last access.

    A click anywhere on the card, except the "⋯" button, opens the project.
    The card only reports what the person asked for.
    """

    open_requested = Signal(int)
    """Emitted with the project identifier when the card is opened."""

    rename_requested = Signal(int, str)
    """Emitted with the project identifier and the name typed for it."""

    duplicate_requested = Signal(int)
    """Emitted with the project identifier to duplicate."""

    move_requested = Signal(int, object)
    """Emitted with the project identifier and a folder id, or None."""

    trash_requested = Signal(int)
    """Emitted with the project identifier to move to the trash."""

    pause_requested = Signal(int)
    """Emitted with the project identifier to pause it."""

    resume_requested = Signal(int)
    """Emitted with the project identifier to resume it."""

    backup_requested = Signal(int)
    """Emitted with the project identifier to export a backup of it."""

    def __init__(self, summary: ProjectSummary, folders: list[tuple[int, str]]) -> None:
        """Build the card.

        Args:
            summary: The project and its progress.
            folders: Identifier and name of every folder, in order.
        """
        super().__init__()
        project = summary.project
        self.project_id = project.id
        self.project_name = project.name
        self._folder_id = project.folder_id
        self._folders = folders
        self._status = summary.status
        self.setObjectName("projectCard")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(f"Abrir {project.name}")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)
        layout.addWidget(Thumbnail())

        self._title = QHBoxLayout()
        self._title.setSpacing(8)
        self.name_label = make_label(project.name, "card-name")
        self.name_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.more_button = make_button("⋯", "card-more")
        self.more_button.setAccessibleName(f"Mais ações: {project.name}")
        self.more_button.setCursor(Qt.CursorShape.ArrowCursor)
        self.more_button.clicked.connect(lambda: self.open_menu())
        self._title.addWidget(self.name_label, 1)
        self._title.addWidget(self.more_button)
        layout.addLayout(self._title)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(summary.percent_done)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        layout.addWidget(self.progress)

        footer = QHBoxLayout()
        percent_text = f"{summary.percent_done}% concluído"
        if summary.status == ProjectStatus.PAUSED:
            percent_text += " · pausado"
        self.percent_label = make_label(percent_text, "muted")
        self.when_label = make_label(
            describe_last_access(
                project.last_accessed_at is not None, project.last_access
            ),
            "muted",
        )
        footer.addWidget(self.percent_label)
        footer.addStretch(1)
        footer.addWidget(self.when_label)
        layout.addLayout(footer)

        self.editor: NameEditor | None = None
        self.menu: QMenu | None = None
        self._menu_position = QPoint()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Open the project on a left click.

        Args:
            event: The mouse event.
        """
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.editor is None
            and self.rect().contains(event.position().toPoint())
        ):
            self.open_requested.emit(self.project_id)
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        """Open the project with Enter or Space.

        Args:
            event: The key press.
        """
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.open_requested.emit(self.project_id)
            return
        super().keyPressEvent(event)

    def open_menu(self, view: str = "main") -> None:
        """Show the actions menu under the "⋯" button.

        Args:
            view: "main" for the actions or "move" for the folder list.
        """
        if view != "move":
            self._menu_position = self.more_button.mapToGlobal(
                QPoint(self.more_button.width() - 220, self.more_button.height())
            )
        menu = self.build_menu(view)
        self.menu = menu
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self._menu_position)

    def build_menu(self, view: str = "main") -> QMenu:
        """Build the actions menu or the list of folders to move to.

        Args:
            view: "main" for the actions or "move" for the folder list.

        Returns:
            The menu, not shown yet.
        """
        menu = QMenu(self)
        menu.setMinimumWidth(220)
        if view == "move":
            menu.setAccessibleName(MOVE_TO_FOLDER)
            back = menu.addAction(f"‹ {MOVE_TO_FOLDER}")
            back.triggered.connect(lambda: self._swap_menu("main"))
            menu.addSeparator()
            targets: list[tuple[int | None, str]] = [(None, NO_FOLDER), *self._folders]
            for folder_id, name in targets:
                action = menu.addAction(name)
                action.setCheckable(True)
                action.setChecked(folder_id == self._folder_id)
                action.triggered.connect(
                    lambda _checked=False, target=folder_id: self.move_requested.emit(
                        self.project_id, target
                    )
                )
            return menu
        menu.setAccessibleName(f"Mais ações: {self.project_name}")
        menu.addAction("Renomear").triggered.connect(self.start_rename)
        menu.addAction("Duplicar").triggered.connect(
            lambda: self.duplicate_requested.emit(self.project_id)
        )
        menu.addAction(f"{MOVE_TO_FOLDER} ›").triggered.connect(
            lambda: self._swap_menu("move")
        )
        if self._status == ProjectStatus.IN_PROGRESS:
            menu.addAction("Pausar").triggered.connect(
                lambda: self.pause_requested.emit(self.project_id)
            )
        elif self._status == ProjectStatus.PAUSED:
            menu.addAction("Retomar").triggered.connect(
                lambda: self.resume_requested.emit(self.project_id)
            )
        menu.addAction("Exportar backup").triggered.connect(
            lambda: self.backup_requested.emit(self.project_id)
        )
        menu.addSeparator()
        menu.addAction(self._trash_action(menu))
        return menu

    def _trash_action(self, menu: QMenu) -> QWidgetAction:
        # A QSS style cannot color one menu item, so this one is a button.
        button = QPushButton("Mover para a lixeira")
        button.setProperty("role", "menu-danger")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        action = QWidgetAction(menu)
        action.setDefaultWidget(button)

        def trash() -> None:
            menu.close()
            self.trash_requested.emit(self.project_id)

        button.clicked.connect(trash)
        return action

    def start_rename(self) -> None:
        """Turn the name into a text field. Enter saves and Esc cancels."""
        self.cancel_rename()
        editor = NameEditor("Novo nome do projeto", RENAME_HINT, self.project_name)
        editor.field.returnPressed.connect(self._submit_rename)
        editor.field.cancelled.connect(self.cancel_rename)
        self.editor = editor
        self.name_label.hide()
        self.more_button.hide()
        self._title.insertWidget(0, editor, 1)
        editor.field.setFocus()

    def cancel_rename(self) -> None:
        """Close the name field, if open, and show the name again."""
        if self.editor is None:
            return
        editor, self.editor = self.editor, None
        editor.hide()
        editor.deleteLater()
        self.name_label.show()
        self.more_button.show()
        self.setFocus()

    def _submit_rename(self) -> None:
        if self.editor is None:
            return
        text = self.editor.field.text()
        if not text.strip():
            return
        self.rename_requested.emit(self.project_id, text)

    def _swap_menu(self, view: str) -> None:
        # The menu closes when an action runs; reopen it in the same place.
        QTimer.singleShot(0, lambda: self.open_menu(view))
