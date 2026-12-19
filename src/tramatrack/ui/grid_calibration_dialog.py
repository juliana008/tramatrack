"""Dialog to place the grid on the chart by hand (RF08).

The grid is always a rectangle: dragging a corner moves the two corners next
to it along, and the opposite corner stays put. The rectangle keeps the tilt
of the grid it started from, so a grid found on a crooked scan stays square
with the page.
"""

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QDialog,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsScene,
    QHBoxLayout,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.grid_calibration import CalibrateGrid
from tramatrack.domain.grid import Grid, InvalidGridError, Point
from tramatrack.ui.grid_preview import GRID_COLOR, chart_pixmap, grid_path
from tramatrack.ui.widgets import make_button, make_label
from tramatrack.ui.zoom_view import ZoomButtons, ZoomView

HANDLE_RADIUS = 8.0
MAX_CELLS = 2000
MIN_SIDE_PX = 4.0
"""Shortest side of the rectangle, in image pixels."""
SAME_ROW = {0: 1, 1: 0, 2: 3, 3: 2}
"""Corner on the same top or bottom side, by corner (top left is 0)."""
SAME_COLUMN = {0: 3, 3: 0, 1: 2, 2: 1}
"""Corner on the same left or right side, by corner."""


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
            self._owner.corner_moved(self)
        return super().itemChange(change, value)


class CalibrationView(ZoomView):
    """The chart with four corner handles and the grid drawn over it."""

    def __init__(self, chart: ChartImage, grid: Grid) -> None:
        """Show the chart with the grid on its current corners.

        Args:
            chart: The chart image.
            grid: Grid to start from. Its top side sets the tilt the
                rectangle keeps.
        """
        super().__init__()
        self.cols = grid.cols
        self.rows = grid.rows
        self._syncing = False
        (x0, y0), (x1, y1) = grid.corners[0], grid.corners[1]
        angle = math.atan2(y1 - y0, x1 - x0)
        self._across = (math.cos(angle), math.sin(angle))
        self._down = (-math.sin(angle), math.cos(angle))
        scene = QGraphicsScene(self)
        self.setScene(scene)
        width, height = chart.width, chart.height
        scene.addPixmap(chart_pixmap(chart))
        bounds = QRectF(0, 0, width, height)
        scene.setSceneRect(bounds)
        self._lines = QGraphicsPathItem()
        self._lines.setPen(QPen(GRID_COLOR, 0))
        self._lines.setZValue(1)
        scene.addItem(self._lines)
        self.handles = [_Handle(bounds, self) for _ in range(4)]
        self._syncing = True
        for handle in self.handles:
            scene.addItem(handle)
        self._syncing = False
        self._place_rectangle(*self._rectangle_of(grid.corners))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(ZoomView.DragMode.NoDrag)

    @property
    def corners(self) -> tuple[Point, Point, Point, Point]:
        """Corners as placed now, in image pixels."""
        points = [(h.pos().x(), h.pos().y()) for h in self.handles]
        return points[0], points[1], points[2], points[3]

    def set_corner(self, index: int, point: Point) -> None:
        """Move a corner by code (top left is 0, then clockwise).

        The rectangle follows, as when the corner is dragged.
        """
        self.handles[index].setPos(point[0], point[1])

    def set_counts(self, cols: int, rows: int) -> None:
        """Change the number of columns and rows drawn."""
        self.cols, self.rows = cols, rows
        self.redraw_grid()

    def corner_moved(self, handle: "_Handle") -> None:
        """Keep the rectangle when the person drags one corner."""
        if self._syncing or handle not in self.handles:
            return
        moved = self.handles.index(handle)
        opposite = (moved + 2) % 4
        anchor = self.handles[opposite].pos()
        point = handle.pos()
        offset = (point.x() - anchor.x(), point.y() - anchor.y())
        along = offset[0] * self._across[0] + offset[1] * self._across[1]
        across = offset[0] * self._down[0] + offset[1] * self._down[1]
        # Never let the corner cross the opposite one: the grid would flip.
        along = _keep_side(along, moved in (1, 2))
        across = _keep_side(across, moved in (2, 3))
        ax, ay = anchor.x(), anchor.y()
        corner = (
            ax + along * self._across[0] + across * self._down[0],
            ay + along * self._across[1] + across * self._down[1],
        )
        # The corner on the side of the opposite one, down from it.
        on_its_side = (ax + across * self._down[0], ay + across * self._down[1])
        # The corner on the top or bottom of the opposite one.
        on_its_row = (ax + along * self._across[0], ay + along * self._across[1])
        self._syncing = True
        handle.setPos(*corner)
        self.handles[SAME_COLUMN[opposite]].setPos(*on_its_side)
        self.handles[SAME_ROW[opposite]].setPos(*on_its_row)
        self._syncing = False
        self.redraw_grid()

    def redraw_grid(self) -> None:
        """Draw the cell lines between the four handles."""
        if not hasattr(self, "_lines") or len(self.handles) < 4:
            return
        corners = tuple((h.pos().x(), h.pos().y()) for h in self.handles)
        self._lines.setPath(grid_path(corners, self.cols, self.rows))  # type: ignore[arg-type]

    def _rectangle_of(
        self, corners: tuple[Point, Point, Point, Point]
    ) -> tuple[Point, float, float]:
        """Return the top left corner, width and height of a rectangle.

        A grid that is not quite a rectangle becomes the rectangle with the
        same tilt that fits it best.
        """
        ox, oy = corners[0]
        along = [
            (x - ox) * self._across[0] + (y - oy) * self._across[1] for x, y in corners
        ]
        down = [(x - ox) * self._down[0] + (y - oy) * self._down[1] for x, y in corners]
        left = (along[0] + along[3]) / 2
        right = (along[1] + along[2]) / 2
        top = (down[0] + down[1]) / 2
        bottom = (down[2] + down[3]) / 2
        origin = (
            ox + left * self._across[0] + top * self._down[0],
            oy + left * self._across[1] + top * self._down[1],
        )
        return origin, max(MIN_SIDE_PX, right - left), max(MIN_SIDE_PX, bottom - top)

    def _place_rectangle(self, origin: Point, width: float, height: float) -> None:
        ox, oy = origin
        points = [
            (ox, oy),
            (ox + width * self._across[0], oy + width * self._across[1]),
            (
                ox + width * self._across[0] + height * self._down[0],
                oy + width * self._across[1] + height * self._down[1],
            ),
            (ox + height * self._down[0], oy + height * self._down[1]),
        ]
        self._syncing = True
        for handle, (x, y) in zip(self.handles, points, strict=True):
            handle.setPos(x, y)
        self._syncing = False
        self.redraw_grid()


def _keep_side(length: float, positive: bool) -> float:
    """Keep a side length on its side of the opposite corner, not too short."""
    if positive:
        return max(MIN_SIDE_PX, length)
    return min(-MIN_SIDE_PX, length)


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
                "Arraste um canto até a borda do grid: o quadro continua "
                "retangular. Informe quantas colunas e linhas ele tem. Ctrl e a "
                "roda do mouse dão zoom; Shift e a roda andam para os lados.",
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
        self.zoom_buttons = ZoomButtons(self.view)
        self.zoom_out_button = self.zoom_buttons.zoom_out_button
        self.zoom_in_button = self.zoom_buttons.zoom_in_button
        controls.addSpacing(24)
        controls.addWidget(self.zoom_buttons)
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
