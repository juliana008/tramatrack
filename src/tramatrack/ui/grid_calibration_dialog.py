"""Dialog to place the grid on the chart by hand (RF08)."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.grid_calibration import CalibrateGrid
from tramatrack.domain.grid import Grid, InvalidGridError, Point
from tramatrack.ui.widgets import make_button, make_label

HANDLE_RADIUS = 8.0
ZOOM_STEP = 1.25
MAX_ZOOM = 16.0
MAX_CELLS = 2000
GRID_COLOR = QColor("#d6336c")


class _Handle(QGraphicsEllipseItem):
    """A draggable corner of the grid, kept inside the chart image."""

    def __init__(self, bounds: QRectF, owner: "CalibrationView") -> None:
        super().__init__(
            -HANDLE_RADIUS, -HANDLE_RADIUS, 2 * HANDLE_RADIUS, 2 * HANDLE_RADIUS
        )
        self._bounds = bounds
        self._owner = owner
        self.setBrush(QBrush(QColor(255, 255, 255, 200)))
        self.setPen(QPen(GRID_COLOR, 2))
        self.setZValue(2)
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )

    def itemChange(  # noqa: N802
        self, change: QGraphicsItem.GraphicsItemChange, value: object
    ) -> object:
        """Keep the handle inside the image and redraw the grid."""
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange and isinstance(
            value, QPointF
        ):
            return QPointF(
                min(max(value.x(), self._bounds.left()), self._bounds.right()),
                min(max(value.y(), self._bounds.top()), self._bounds.bottom()),
            )
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self._owner.redraw_grid()
        return super().itemChange(change, value)


class CalibrationView(QGraphicsView):
    """The chart with four corner handles and the grid drawn over it."""

    def __init__(self, chart: ChartImage, grid: Grid) -> None:
        """Show the chart with the grid on its current corners.

        Args:
            chart: The chart image.
            grid: Grid to start from.
        """
        super().__init__()
        self.cols = grid.cols
        self.rows = grid.rows
        self._zoom = 1.0
        scene = QGraphicsScene(self)
        self.setScene(scene)
        height, width = chart.pixels.shape[:2]
        image = QImage(
            chart.pixels.data, width, height, 3 * width, QImage.Format.Format_RGB888
        )
        scene.addPixmap(QPixmap.fromImage(image.copy()))
        bounds = QRectF(0, 0, width, height)
        scene.setSceneRect(bounds)
        self._lines = QGraphicsPathItem()
        self._lines.setPen(QPen(GRID_COLOR, 0))
        self._lines.setZValue(1)
        scene.addItem(self._lines)
        self.handles = [_Handle(bounds, self) for _ in range(4)]
        for handle, (x, y) in zip(self.handles, grid.corners, strict=True):
            scene.addItem(handle)
            handle.setPos(x, y)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.redraw_grid()

    @property
    def corners(self) -> tuple[Point, Point, Point, Point]:
        """Corners as placed now, in image pixels."""
        points = [(h.pos().x(), h.pos().y()) for h in self.handles]
        return points[0], points[1], points[2], points[3]

    def set_corner(self, index: int, point: Point) -> None:
        """Move a corner by code (top left is 0, then clockwise)."""
        self.handles[index].setPos(point[0], point[1])

    def set_counts(self, cols: int, rows: int) -> None:
        """Change the number of columns and rows drawn."""
        self.cols, self.rows = cols, rows
        self.redraw_grid()

    def redraw_grid(self) -> None:
        """Draw the cell lines between the four handles."""
        if not hasattr(self, "_lines") or len(self.handles) < 4:
            return
        tl, tr, br, bl = (QPointF(h.pos()) for h in self.handles)
        path = QPainterPath()
        for i in range(self.cols + 1):
            u = i / self.cols
            path.moveTo(tl + (tr - tl) * u)
            path.lineTo(bl + (br - bl) * u)
        for j in range(self.rows + 1):
            v = j / self.rows
            path.moveTo(tl + (bl - tl) * v)
            path.lineTo(tr + (br - tr) * v)
        self._lines.setPath(path)

    @property
    def zoom(self) -> float:
        """Current zoom factor."""
        return self._zoom

    def zoom_by(self, factor: float) -> None:
        """Zoom in (factor above 1) or out, within limits."""
        target = min(max(self._zoom * factor, 0.1), MAX_ZOOM)
        self.scale(target / self._zoom, target / self._zoom)
        self._zoom = target

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt name)
        """Zoom with Ctrl and the wheel; the wheel alone scrolls."""
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_by(ZOOM_STEP if event.angleDelta().y() > 0 else 1 / ZOOM_STEP)
            event.accept()
        else:
            super().wheelEvent(event)


class GridCalibrationDialog(QDialog):
    """Modal screen where the person drags the corners and sets the count."""

    def __init__(
        self, chart: ChartImage, grid: Grid, parent: QWidget | None = None
    ) -> None:
        """Open the dialog on a first guess of the grid.

        Args:
            chart: The imported chart.
            grid: First guess, to be adjusted.
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setWindowTitle("Ajustar o grid")
        self.resize(1000, 700)
        self._chart = chart
        self.result_grid: Grid | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(make_label("Ajuste o grid à mão", "heading"))
        layout.addWidget(
            make_label(
                "Arraste os quatro cantos até as bordas do grid e informe quantas "
                "colunas e linhas ele tem. Ctrl e a roda do mouse dão zoom.",
                "muted",
            )
        )
        self.view = CalibrationView(chart, grid)
        layout.addWidget(self.view, 1)

        controls = QHBoxLayout()
        self.cols_box = self._spin(grid.cols)
        self.rows_box = self._spin(grid.rows)
        controls.addWidget(make_label("Colunas"))
        controls.addWidget(self.cols_box)
        controls.addWidget(make_label("Linhas"))
        controls.addWidget(self.rows_box)
        self.zoom_out_button = make_button("−")
        self.zoom_in_button = make_button("+")
        controls.addSpacing(24)
        controls.addWidget(self.zoom_out_button)
        controls.addWidget(self.zoom_in_button)
        controls.addStretch(1)
        self.error_label = make_label("", "muted")
        controls.addWidget(self.error_label)
        self.cancel_button = make_button("Cancelar")
        self.apply_button = make_button("Aplicar", "primary")
        controls.addWidget(self.cancel_button)
        controls.addWidget(self.apply_button)
        layout.addLayout(controls)

        self.cols_box.valueChanged.connect(self._counts_changed)
        self.rows_box.valueChanged.connect(self._counts_changed)
        self.zoom_in_button.clicked.connect(lambda: self.view.zoom_by(ZOOM_STEP))
        self.zoom_out_button.clicked.connect(lambda: self.view.zoom_by(1 / ZOOM_STEP))
        self.cancel_button.clicked.connect(self.reject)
        self.apply_button.clicked.connect(self._apply)

    @staticmethod
    def _spin(value: int) -> QSpinBox:
        box = QSpinBox()
        box.setRange(1, MAX_CELLS)
        box.setValue(value)
        return box

    def _counts_changed(self) -> None:
        self.view.set_counts(self.cols_box.value(), self.rows_box.value())

    def _apply(self) -> None:
        try:
            self.result_grid = CalibrateGrid().run(
                self._chart,
                self.cols_box.value(),
                self.rows_box.value(),
                self.view.corners,
            )
        except InvalidGridError:
            self.error_label.setText(
                "Os cantos precisam formar um quadrilátero, em ordem horária."
            )
            return
        self.accept()
