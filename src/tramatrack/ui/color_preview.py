"""Preview of the chart redrawn with the colors found (Cores step).

Each cell is painted with the color it was given, on a grid with a bold line
every ten cells, so the person can compare it with the original chart before
going on.
"""

import numpy as np
import numpy.typing as npt
from PySide6.QtCore import QRectF, QSize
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
DIM_SHARE = 0.85
"""While colors are highlighted, the others fade this much into the background."""
PALE = (246, 241, 233)
"""Background the other colors fade into."""
DARK = (70, 66, 62)
"""Background used instead when a highlighted color is itself very light."""
LIGHT_COLOR = 200
"""A color with a brightness above this is very light."""
PREFERRED_PX = 200
"""Side the preview asks for; the layout gives it whatever room there is."""


def color_grid_image(
    colors: ChartColors, highlighted: frozenset[int] = frozenset()
) -> npt.NDArray[np.uint8]:
    """Draw the cells of a chart with their colors and the grid lines.

    Args:
        colors: The palette and the color of each cell.
        highlighted: Positions in the palette of the colors to make stand
            out; the others fade. Empty shows every color as it is.

    Returns:
        An RGB image, CELL_PX pixels per cell plus one line on the right and
        bottom edges.
    """
    palette = np.array(colors.palette, dtype=np.uint8).reshape(-1, 3)
    cells = np.array(colors.cells, dtype=np.intp)
    if highlighted:
        palette = _fade_others(palette, highlighted)
    rows, cols = cells.shape
    image = np.repeat(np.repeat(palette[cells], CELL_PX, axis=0), CELL_PX, axis=1)
    padded = np.pad(image, ((0, 1), (0, 1), (0, 0)), mode="edge")
    shaded = (
        padded.astype(np.float32)
        * _shades(rows)[:, None, None]
        * _shades(cols)[None, :, None]
    )
    return np.clip(np.rint(shaded), 0, 255).astype(np.uint8)


def _fade_others(
    palette: npt.NDArray[np.uint8], highlighted: frozenset[int]
) -> npt.NDArray[np.uint8]:
    """Fade every color of the palette that is not highlighted."""
    keep = np.array([index in highlighted for index in range(len(palette))])
    brightness = palette[keep] @ np.array([0.299, 0.587, 0.114])
    background = DARK if (brightness > LIGHT_COLOR).any() else PALE
    faded = palette * (1 - DIM_SHARE) + np.array(background) * DIM_SHARE
    return np.where(keep[:, None], palette, np.rint(faded)).astype(np.uint8)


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
        self.highlighted: frozenset[int] = frozenset()
        self._colors: ChartColors | None = None

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Ask for little room, so a tall chart is fitted, never scrolled to."""
        return QSize(PREFERRED_PX, PREFERRED_PX)

    def highlight(self, positions: frozenset[int]) -> None:
        """Make some colors stand out, keeping the zoom.

        Args:
            positions: Positions in the palette; empty shows all colors.
        """
        if positions != self.highlighted:
            self.highlighted = positions
            self.show_colors(self._colors)

    def show_colors(self, colors: ChartColors | None) -> None:
        """Redraw the chart with other colors, keeping the zoom.

        Args:
            colors: The palette and the cells, or None to show nothing.
        """
        self._colors = colors
        if colors is None:
            self._item.setPixmap(QPixmap())
            self.size_shown = (0, 0)
            return
        pixels = np.ascontiguousarray(color_grid_image(colors, self.highlighted))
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
