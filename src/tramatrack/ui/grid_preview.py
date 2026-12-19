"""Read-only preview of the grid drawn over the chart (RF09)."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QGraphicsPathItem,
    QGraphicsScene,
    QGraphicsView,
)

from tramatrack.application.chart_import import ChartImage
from tramatrack.domain.grid import Grid, Point

GRID_COLOR = QColor("#d6336c")


def chart_pixmap(chart: ChartImage) -> QPixmap:
    """Convert the chart pixels to a pixmap.

    Args:
        chart: The chart image.

    Returns:
        The same image for Qt.
    """
    image = QImage(
        chart.pixels.data,
        chart.width,
        chart.height,
        3 * chart.width,
        QImage.Format.Format_RGB888,
    )
    return QPixmap.fromImage(image.copy())


def grid_path(
    corners: tuple[Point, Point, Point, Point], cols: int, rows: int
) -> QPainterPath:
    """Build the cell lines between four corners.

    Args:
        corners: Top left, top right, bottom right and bottom left, in pixels.
        cols: Number of columns.
        rows: Number of rows.

    Returns:
        A path with one line for each cell edge.
    """
    tl, tr, br, bl = (QPointF(x, y) for x, y in corners)
    path = QPainterPath()
    for i in range(cols + 1):
        u = i / cols
        path.moveTo(tl + (tr - tl) * u)
        path.lineTo(bl + (br - bl) * u)
    for j in range(rows + 1):
        v = j / rows
        path.moveTo(tl + (bl - tl) * v)
        path.lineTo(tr + (br - tr) * v)
    return path


class GridPreview(QGraphicsView):
    """The chart, fitted to the view, with the grid lines drawn over it."""

    def __init__(self, chart: ChartImage, grid: Grid | None) -> None:
        """Show the chart, with the grid when there is one.

        Args:
            chart: The chart image.
            grid: Grid to draw, or None to show only the chart.
        """
        super().__init__()
        scene = QGraphicsScene(self)
        self.setScene(scene)
        scene.addPixmap(chart_pixmap(chart))
        scene.setSceneRect(QRectF(0, 0, chart.width, chart.height))
        self._lines = QGraphicsPathItem()
        self._lines.setPen(QPen(GRID_COLOR, 0))
        scene.addItem(self._lines)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_grid(grid)

    def set_grid(self, grid: Grid | None) -> None:
        """Draw another grid, or none.

        Args:
            grid: Grid to draw, or None to clear the lines.
        """
        self.has_grid = grid is not None
        self._lines.setPath(
            QPainterPath()
            if grid is None
            else grid_path(grid.corners, grid.cols, grid.rows)
        )

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the whole chart in view."""
        super().resizeEvent(event)
        self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
