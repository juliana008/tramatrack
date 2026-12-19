"""Preview of the chart redrawn with the colors found (Cores step).

Each cell is painted with the color it was given, on a grid with a bold line
every ten cells, so the person can compare it with the original chart before
going on.
"""

import numpy as np
import numpy.typing as npt
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene

from tramatrack.domain.colors import ChartColors
from tramatrack.ui.zoom_view import ZoomView

CELL_PX = 12
"""Side of a cell in the preview image, line included."""
BOLD_EVERY = 10
"""A darker line every this many cells, as on printed charts."""
LINE_SHADE = 0.78
"""Thin lines darken the cell color to this share."""
BOLD_SHADE = 0.45
"""Bold lines darken the cell color to this share."""


def color_grid_image(colors: ChartColors) -> npt.NDArray[np.uint8]:
    """Draw the cells of a chart with their colors and the grid lines.

    Args:
        colors: The palette and the color of each cell.

    Returns:
        An RGB image, CELL_PX pixels per cell plus one line on the right and
        bottom edges.
    """
    palette = np.array(colors.palette, dtype=np.uint8).reshape(-1, 3)
    cells = np.array(colors.cells, dtype=np.intp)
    rows, cols = cells.shape
    image = np.repeat(np.repeat(palette[cells], CELL_PX, axis=0), CELL_PX, axis=1)
    padded = np.pad(image, ((0, 1), (0, 1), (0, 0)), mode="edge")
    shaded = (
        padded.astype(np.float32)
        * _shades(rows)[:, None, None]
        * _shades(cols)[None, :, None]
    )
    return np.clip(np.rint(shaded), 0, 255).astype(np.uint8)


def _shades(cells: int) -> npt.NDArray[np.float32]:
    """How much each pixel along one side is darkened by the grid lines."""
    shades = np.ones(cells * CELL_PX + 1, dtype=np.float32)
    shades[::CELL_PX] = LINE_SHADE
    shades[:: CELL_PX * BOLD_EVERY] = BOLD_SHADE
    shades[[0, -1]] = BOLD_SHADE
    return shades


class ColorGridPreview(ZoomView):
    """The chart redrawn with the colors found, to zoom into."""

    def __init__(self) -> None:
        """Start empty, until there are colors to show."""
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self._item = QGraphicsPixmapItem()
        self.scene().addItem(self._item)
        self.setAccessibleName("Prévia do gráfico com as cores encontradas")
        self.size_shown: tuple[int, int] = (0, 0)

    def show_colors(self, colors: ChartColors | None) -> None:
        """Redraw the chart with other colors, keeping the zoom.

        Args:
            colors: The palette and the cells, or None to show nothing.
        """
        if colors is None:
            self._item.setPixmap(QPixmap())
            self.size_shown = (0, 0)
            return
        pixels = np.ascontiguousarray(color_grid_image(colors))
        height, width = pixels.shape[:2]
        image = QImage(
            pixels.data, width, height, 3 * width, QImage.Format.Format_RGB888
        )
        self._item.setPixmap(QPixmap.fromImage(image.copy()))
        self.size_shown = (len(colors.cells[0]), len(colors.cells))
        rect = QRectF(0, 0, width, height)
        if rect != self.sceneRect():
            self.scene().setSceneRect(rect)
            self.fit()
        elif self.fitted:
            self.fit()
