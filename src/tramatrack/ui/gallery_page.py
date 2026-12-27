"""The "Galeria" screen: the photos of all the projects."""

from collections.abc import Collection, Sequence
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QIcon,
    QImageIOHandler,
    QImageReader,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.photos import GalleryPhoto
from tramatrack.ui.cards import make_scroll
from tramatrack.ui.responsive import NARROW_PAGE, FlowLayout
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label

THUMBNAIL = QSize(200, 150)
"""Room for the picture of one photo in the grid."""

UNREADABLE = "Não foi possível abrir esta foto."
ADD_HINT = (
    "Para adicionar, abra os três pontinhos (⋯) de um projeto e escolha "
    "“Adicionar fotos”."
)


def load_picture(path: Path, bounds: QSize) -> QPixmap:
    """Read a photo no larger than the bounds, turned as the camera held it.

    Args:
        path: The image file.
        bounds: Largest width and height wanted.

    Returns:
        The picture, or an empty pixmap when the file cannot be read.
    """
    reader = QImageReader(str(path))
    reader.setDecideFormatFromContent(True)
    reader.setAutoTransform(True)
    size = reader.size()
    # The size is of the file as stored, before the camera rotation.
    turned = (
        reader.transformation() & QImageIOHandler.Transformation.TransformationRotate90
    )
    box = bounds.transposed() if turned.value else bounds
    if size.width() > box.width() or size.height() > box.height():
        reader.setScaledSize(size.scaled(box, Qt.AspectRatioMode.KeepAspectRatio))
    return QPixmap.fromImage(reader.read())


class PhotoTile(QToolButton):
    """One photo of the grid with the name of its project under it."""

    def __init__(self, item: GalleryPhoto, picture: QPixmap) -> None:
        """Build the tile.

        Args:
            item: The photo.
            picture: Its thumbnail; empty when the file cannot be read.
        """
        super().__init__()
        self.photo_id = item.photo.id
        self.project_name = item.project_name
        self.setProperty("role", "photo")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setIcon(QIcon(picture))
        self.setIconSize(THUMBNAIL)
        self.setFixedSize(THUMBNAIL.width() + 20, THUMBNAIL.height() + 48)
        self.setAccessibleName(f"Abrir foto de {item.project_name}")
        self.setToolTip(item.project_name)
        self._show_name()

    def changeEvent(self, event: object) -> None:  # noqa: N802 (Qt name)
        """Cut the name again when the text size changes.

        Args:
            event: The change event.
        """
        super().changeEvent(event)  # type: ignore[arg-type]
        self._show_name()

    def _show_name(self) -> None:
        name = self.fontMetrics().elidedText(
            self.project_name, Qt.TextElideMode.ElideRight, THUMBNAIL.width()
        )
        # "&" would otherwise underline the next letter.
        text = name.replace("&", "&&")
        if text != self.text():
            self.setText(text)


class PhotoDialog(QDialog):
    """A photo in large size, with "Apagar foto" and "Fechar"."""

    def __init__(self, item: GalleryPhoto, parent: QWidget) -> None:
        """Build the dialog.

        Args:
            item: The photo.
            parent: The window it opens over.
        """
        super().__init__(parent)
        self.setWindowTitle(item.project_name)
        window = parent.window().size()
        self.resize(window * 0.9)
        self.delete_requested = False
        screen = self.screen().availableSize()
        self._picture = load_picture(item.path, screen)

        layout = self._layout = QVBoxLayout(self)
        self.picture_label = QLabel()
        self.picture_label.setAccessibleName(f"Foto de {item.project_name}")
        self.picture_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture_label.setMinimumSize(1, 1)
        self.picture_label.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored
        )
        if self._picture.isNull():
            self.picture_label.setText(UNREADABLE)
        layout.addWidget(self.picture_label, 1)
        buttons = QHBoxLayout()
        self.delete_button = make_button("Apagar foto", "quiet")
        self.delete_button.setAutoDefault(False)
        self.delete_button.clicked.connect(self._ask_delete)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        self.close_button = make_button("Fechar", "primary")
        self.close_button.setDefault(True)
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Fit the photo to the dialog.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        self._layout.activate()
        room = self.picture_label.size()
        if self._picture.isNull():
            return
        picture = self._picture
        if picture.width() > room.width() or picture.height() > room.height():
            picture = picture.scaled(
                room,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.picture_label.setPixmap(picture)

    def confirm_delete(self) -> bool:
        """Ask whether to delete the photo.

        Returns:
            True when the person chooses to delete it.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Galeria")
        box.setText("Apagar esta foto?")
        box.setInformativeText("O arquivo original não é apagado.")
        keep = box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
        delete = box.addButton("Apagar", QMessageBox.ButtonRole.AcceptRole)
        delete.setProperty("role", "danger")
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.exec()
        return box.clickedButton() is delete

    def _ask_delete(self) -> None:
        if self.confirm_delete():
            self.delete_requested = True
            self.accept()


class GalleryPage(QWidget):
    """Grid of photos with one check box per project.

    The page only reports what the person asked for; a presenter calls the
    use cases and refreshes it.
    """

    filter_changed = Signal()
    """Emitted when a project is checked or unchecked."""

    open_requested = Signal(int)
    """Emitted with the identifier of a photo to see it large."""

    projects_requested = Signal()
    """Emitted when the person asks to go back to Projetos."""

    def __init__(self) -> None:
        """Build the page showing the empty state."""
        super().__init__()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        layout = self._layout = QVBoxLayout(content)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(20)
        layout.addWidget(make_label("Galeria", "heading"))

        self.filters = QWidget()
        self._filter_layout = FlowLayout(self.filters, spacing=20)
        layout.addWidget(self.filters)
        self.grid = QWidget()
        self._grid_layout = FlowLayout(self.grid, spacing=16)
        layout.addWidget(self.grid)

        self.nothing = QWidget()
        nothing_layout = QVBoxLayout(self.nothing)
        nothing_layout.setSpacing(10)
        self.back_button = make_button("Voltar para Projetos", "link")
        self.back_button.clicked.connect(self.projects_requested)
        hint = make_label(ADD_HINT, "muted")
        hint.setWordWrap(True)
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nothing_layout.addWidget(
            make_label("Nenhuma foto ainda", "heading"),
            alignment=Qt.AlignmentFlag.AlignHCenter,
        )
        nothing_layout.addWidget(hint)
        nothing_layout.addWidget(
            self.back_button, alignment=Qt.AlignmentFlag.AlignHCenter
        )
        layout.addWidget(self.nothing)
        layout.addStretch(1)
        outer.addWidget(make_scroll(content))

        self.checks: dict[int, QCheckBox] = {}
        self.tiles: list[PhotoTile] = []
        self._pictures: dict[tuple[Path, str], QPixmap] = {}
        self.toast = Toast(self)
        self.show_photos([])

    def checked_projects(self) -> set[int]:
        """Return the identifiers of the projects checked."""
        return {key for key, check in self.checks.items() if check.isChecked()}

    def show_projects(
        self, projects: Sequence[tuple[int, str]], checked: Collection[int]
    ) -> None:
        """Show one check box for each project that has photos.

        Args:
            projects: Identifier and name of each project.
            checked: Identifiers of the ones that start checked.
        """
        _clear(self._filter_layout)
        self.checks = {}
        for project_id, name in projects:
            check = QCheckBox(name.replace("&", "&&"))
            check.setChecked(project_id in checked)
            check.toggled.connect(lambda _on: self.filter_changed.emit())
            self._filter_layout.addWidget(check)
            self.checks[project_id] = check

    def show_photos(self, photos: Sequence[GalleryPhoto]) -> None:
        """Show the photos, or the empty state when there are none.

        Args:
            photos: The photos, in order.
        """
        _clear(self._grid_layout)
        self.tiles = []
        for item in photos:
            key = (item.path, item.photo.added_at.isoformat())
            if key not in self._pictures:
                self._pictures[key] = load_picture(item.path, THUMBNAIL)
            tile = PhotoTile(item, self._pictures[key])
            tile.clicked.connect(
                lambda _=False, i=item.photo.id: self.open_requested.emit(i)
            )
            self._grid_layout.addWidget(tile)
            self.tiles.append(tile)
        self.filters.setVisible(bool(photos))
        self.grid.setVisible(bool(photos))
        self.nothing.setVisible(not photos)

    def view_photo(self, item: GalleryPhoto) -> bool:
        """Show a photo in large size.

        Args:
            item: The photo.

        Returns:
            True when the person chose to delete it, and confirmed.
        """
        dialog = PhotoDialog(item, self)
        dialog.exec()
        dialog.deleteLater()
        return dialog.delete_requested

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Narrow the margins in a small window and keep the notice at the bottom.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        side = 20 if self.width() < NARROW_PAGE else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self.toast.reposition()


def _clear(layout: FlowLayout) -> None:
    while (item := layout.takeAt(0)) is not None:
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
