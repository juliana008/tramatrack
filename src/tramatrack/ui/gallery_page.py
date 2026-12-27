"""The "Galeria" screen: the photos of all the projects."""

from collections.abc import Collection, Sequence
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QIcon,
    QImageIOHandler,
    QImageReader,
    QKeySequence,
    QMouseEvent,
    QPixmap,
    QResizeEvent,
    QShortcut,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QHBoxLayout,
    QMessageBox,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.photos import GalleryPhoto
from tramatrack.ui.cards import make_scroll
from tramatrack.ui.responsive import NARROW_PAGE, FlowLayout
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label
from tramatrack.ui.zoom_view import ZoomView

THUMBNAIL = QSize(320, 240)
"""Room for the picture of one photo in the grid."""

FULL_PICTURE = QSize(8000, 8000)
"""Largest photo read to be seen large, so zooming in still shows detail."""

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


class PhotoView(ZoomView):
    """The large photo: the wheel zooms and the right button drags it."""

    outside_clicked = Signal()
    """Emitted when the left button is pressed beside the photo."""

    def __init__(self) -> None:
        """Build the view with no photo."""
        super().__init__()
        scene = QGraphicsScene(self)
        self.setScene(scene)
        self.picture = QGraphicsPixmapItem()
        self.picture.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        scene.addItem(self.picture)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("background: transparent;")
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def show_picture(self, picture: QPixmap) -> None:
        """Show a picture, whole.

        Args:
            picture: The picture.
        """
        self.picture.setPixmap(picture)
        self.scene().setSceneRect(self.picture.boundingRect())
        self.fit()

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Report a left click beside the photo; one on it does nothing.

        Args:
            event: The mouse event.
        """
        if event.button() != Qt.MouseButton.LeftButton:
            super().mousePressEvent(event)
            return
        # Qt would pass the click on to the viewer, which closes on it.
        event.accept()
        point = self.mapToScene(event.position().toPoint())
        if not self.picture.sceneBoundingRect().contains(point):
            self.outside_clicked.emit()


class PhotoViewer(QWidget):
    """A photo in large size, in place of the grid, not in another window."""

    delete_requested = Signal(int)
    """Emitted with the identifier of the photo, once the person confirmed."""

    closed = Signal()
    """Emitted when the person goes back to the grid."""

    def __init__(self) -> None:
        """Build the viewer with no photo."""
        super().__init__()
        self.photo_id: int | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        self.title = make_label("", "panel-heading")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.title)
        self.view = PhotoView()
        self.view.outside_clicked.connect(self.closed)
        layout.addWidget(self.view, 1)
        self.unreadable = make_label(UNREADABLE, "muted")
        self.unreadable.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.unreadable, 1)
        buttons = QHBoxLayout()
        self.delete_button = make_button("Apagar foto", "quiet")
        self.delete_button.clicked.connect(self._ask_delete)
        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        self.close_button = make_button("Fechar", "primary")
        self.close_button.clicked.connect(self.closed)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

        escape = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        escape.activated.connect(self.closed)

    def show_photo(self, item: GalleryPhoto) -> None:
        """Take the photo to show.

        Args:
            item: The photo.
        """
        self.photo_id = item.photo.id
        self.title.setText(item.project_name)
        self.view.setAccessibleName(f"Foto de {item.project_name}")
        picture = load_picture(item.path, FULL_PICTURE)
        self.view.setVisible(not picture.isNull())
        self.unreadable.setVisible(picture.isNull())
        self.view.show_picture(picture)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Close on a click around the photo and the buttons.

        Args:
            event: The mouse event.
        """
        if event.button() == Qt.MouseButton.LeftButton:
            self.closed.emit()
            return
        super().mousePressEvent(event)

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
        if self.photo_id is not None and self.confirm_delete():
            self.delete_requested.emit(self.photo_id)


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
        self._grid_screen = make_scroll(content)
        self.viewer = PhotoViewer()
        self.viewer.closed.connect(self.close_photo)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._grid_screen)
        self.stack.addWidget(self.viewer)
        outer.addWidget(self.stack)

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
                self._pictures[key] = load_picture(item.path, THUMBNAIL * 2)
            tile = PhotoTile(item, self._pictures[key])
            tile.clicked.connect(
                lambda _=False, i=item.photo.id: self.open_requested.emit(i)
            )
            self._grid_layout.addWidget(tile)
            self.tiles.append(tile)
        self.filters.setVisible(bool(photos))
        self.grid.setVisible(bool(photos))
        self.nothing.setVisible(not photos)

    def show_photo(self, item: GalleryPhoto) -> None:
        """Show a photo in large size, in place of the grid.

        Args:
            item: The photo.
        """
        self.toast.hide()
        self.stack.setCurrentWidget(self.viewer)
        self.viewer.show_photo(item)
        self.viewer.close_button.setFocus()

    def close_photo(self) -> None:
        """Go back to the grid, where the person was."""
        self.stack.setCurrentWidget(self._grid_screen)
        for tile in self.tiles:
            if tile.photo_id == self.viewer.photo_id:
                tile.setFocus()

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
