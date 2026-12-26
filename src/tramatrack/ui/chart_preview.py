"""Small picture of a chart, as it will look once stitched."""

import sqlite3
from collections.abc import Callable
from datetime import datetime

import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QResizeEvent
from PySide6.QtWidgets import QSizePolicy, QWidget

from tramatrack.domain.project import Project
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.ui.style import BORDER, SIDEBAR

THUMBNAIL_COLUMNS = 16
THUMBNAIL_ROWS = 10
TALLEST = 220
"""A thumbnail stops growing here, however wide its card is."""


def preview_image(chart: StitchChart) -> QImage:
    """Draw a chart with one pixel for each cell.

    Args:
        chart: The chart to draw.

    Returns:
        An image as wide as the grid, with the color of each cell. A half
        stitch is mixed with the color under it.
    """
    palette = np.array([color.rgb for color in chart.colors], dtype=np.uint8)
    pixels = palette[np.array(chart.cells, dtype=np.intp)]
    for half in chart.halves:
        mixed = (
            pixels[half.row, half.col].astype(np.uint16) + palette[half.color]
        ) // 2
        pixels[half.row, half.col] = mixed.astype(np.uint8)
    pixels = np.ascontiguousarray(pixels)
    height, width = pixels.shape[:2]
    image = QImage(pixels.data, width, height, 3 * width, QImage.Format.Format_RGB888)
    return image.copy()


def fabric_color(chart: StitchChart) -> QColor | None:
    """Return the color of the fabric of a chart, if one was marked.

    Args:
        chart: The chart.

    Returns:
        The color, or None when no color is the fabric.
    """
    for color in chart.colors:
        if color.fabric:
            return QColor(*color.rgb)
    return None


class ChartPreview:
    """What a thumbnail needs to draw one chart."""

    def __init__(self, chart: StitchChart) -> None:
        """Draw the chart once.

        Args:
            chart: The chart.
        """
        self.image = preview_image(chart)
        self.fabric = fabric_color(chart)


class ChartPreviews:
    """Previews of the saved projects, drawn once and kept in memory.

    The chart of a project does not change after it is created, so a preview
    stays good for as long as the application runs.
    """

    def __init__(self, load: Callable[[int], StitchChart | None]) -> None:
        """Start with no previews.

        Args:
            load: Returns the chart of a project, or None when it has none.
        """
        self._load = load
        self._kept: dict[tuple[int, datetime], ChartPreview] = {}

    def of(self, project: Project) -> ChartPreview | None:
        """Return the preview of a project.

        Args:
            project: The project.

        Returns:
            The preview, or None when the project has no chart or it cannot
            be read.
        """
        # The creation date tells apart a new project that reuses an id.
        key = (project.id, project.created_at)
        kept = self._kept.get(key)
        if kept is not None:
            return kept
        try:
            chart = self._load(project.id)
        except (sqlite3.Error, ValueError):
            return None
        if chart is None:
            return None
        preview = self._kept[key] = ChartPreview(chart)
        return preview


class Thumbnail(QWidget):
    """Preview of a chart, or an empty stitching grid without one."""

    def __init__(self, preview: ChartPreview | None = None) -> None:
        """Build the thumbnail.

        Args:
            preview: The chart to show, or None for an empty grid.
        """
        super().__init__()
        self.preview = preview
        self.setAccessibleName("")
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def set_preview(self, preview: ChartPreview | None) -> None:
        """Show another chart.

        Args:
            preview: The chart to show, or None for an empty grid.
        """
        self.preview = preview
        self.update()

    def hasHeightForWidth(self) -> bool:  # noqa: N802 (Qt name)
        """Keep the 16 by 10 proportion of the prototype."""
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt name)
        """Return the height for a width.

        Args:
            width: Width of the thumbnail.

        Returns:
            Height that keeps the 16 by 10 proportion. A width over the maximum
            counts as the maximum: a layout may ask with the whole window, and
            on a hidden page of a stack that height stretches the others.
        """
        return min(width, self.maximumWidth()) * THUMBNAIL_ROWS // THUMBNAIL_COLUMNS

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Return a small default size."""
        return QSize(160, 100)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Follow the width with the height, unless the size was fixed.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        if self.minimumWidth() != self.maximumWidth():
            height = min(self.heightForWidth(self.width()), TALLEST)
            if height != self.height():
                self.setFixedHeight(height)

    def image_rect(self) -> QRectF:
        """Return where the chart is drawn: centered, with its proportion."""
        if self.preview is None:
            return QRectF()
        image = self.preview.image
        scale = min(self.width() / image.width(), self.height() / image.height())
        width, height = image.width() * scale, image.height() * scale
        return QRectF(
            (self.width() - width) / 2, (self.height() - height) / 2, width, height
        )

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Draw the chart, or a pale fabric with grid lines.

        Args:
            event: The paint event.
        """
        painter = QPainter(self)
        preview = self.preview
        if preview is None:
            self._paint_empty(painter)
            return
        painter.fillRect(self.rect(), preview.fabric or QColor(SIDEBAR))
        rect = self.image_rect()
        # Enlarged cells stay square; a reduced chart is smoothed.
        smooth = rect.width() < preview.image.width()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, smooth)
        painter.drawImage(rect, preview.image)
        painter.setPen(QColor(BORDER))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.rect().adjusted(0, 0, -1, -1))

    def _paint_empty(self, painter: QPainter) -> None:
        painter.fillRect(self.rect(), QColor(SIDEBAR))
        painter.setPen(QColor(BORDER))
        width, height = self.width(), self.height()
        for column in range(1, THUMBNAIL_COLUMNS):
            x = column * width // THUMBNAIL_COLUMNS
            painter.drawLine(x, 0, x, height)
        for row in range(1, THUMBNAIL_ROWS):
            y = row * height // THUMBNAIL_ROWS
            painter.drawLine(0, y, width, y)
