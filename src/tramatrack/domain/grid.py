"""The grid of a chart: where it lies on the page and how many cells it has."""

import math
from dataclasses import dataclass, replace

Point = tuple[float, float]
"""A position on the chart image, as x and y in pixels."""


class InvalidGridError(ValueError):
    """The grid has no cells or its corners do not make a shape."""


@dataclass(frozen=True)
class Grid:
    """The cells of a chart, as columns and rows inside four corners.

    The corners are the outer corners of the grid on the chart image. They
    are four separate points, not a rectangle, so a crooked scan or a photo
    taken at an angle can still be described.

    Attributes:
        cols: Number of columns of cells.
        rows: Number of rows of cells.
        top_left: Top left corner, in image pixels.
        top_right: Top right corner, in image pixels.
        bottom_right: Bottom right corner, in image pixels.
        bottom_left: Bottom left corner, in image pixels.
    """

    cols: int
    rows: int
    top_left: Point
    top_right: Point
    bottom_right: Point
    bottom_left: Point

    def __post_init__(self) -> None:
        """Check that the grid has cells and a size.

        Raises:
            InvalidGridError: If there are no columns or rows, or the corners
                leave no room for the cells.
        """
        if self.cols < 1 or self.rows < 1:
            msg = f"A grid needs cells, got {self.cols} x {self.rows}"
            raise InvalidGridError(msg)
        if self.width <= 0 or self.height <= 0:
            msg = "The corners of the grid leave no room for the cells"
            raise InvalidGridError(msg)

    @property
    def corners(self) -> tuple[Point, Point, Point, Point]:
        """Top left, top right, bottom right and bottom left corners."""
        return self.top_left, self.top_right, self.bottom_right, self.bottom_left

    @property
    def width(self) -> float:
        """Mean length of the top and bottom edges, in pixels."""
        top = math.dist(self.top_left, self.top_right)
        bottom = math.dist(self.bottom_left, self.bottom_right)
        return (top + bottom) / 2

    @property
    def height(self) -> float:
        """Mean length of the left and right edges, in pixels."""
        left = math.dist(self.top_left, self.bottom_left)
        right = math.dist(self.top_right, self.bottom_right)
        return (left + right) / 2

    @property
    def cell_width(self) -> float:
        """Mean width of a cell, in pixels."""
        return self.width / self.cols

    @property
    def cell_height(self) -> float:
        """Mean height of a cell, in pixels."""
        return self.height / self.rows

    @property
    def cell_count(self) -> int:
        """Number of cells of the grid."""
        return self.cols * self.rows

    def with_size(self, cols: int, rows: int) -> "Grid":
        """Return the same corners divided into another number of cells.

        Args:
            cols: New number of columns.
            rows: New number of rows.

        Returns:
            A new grid with the same corners.

        Raises:
            InvalidGridError: If there are no columns or rows.
        """
        return replace(self, cols=cols, rows=rows)

    def with_corners(
        self,
        top_left: Point,
        top_right: Point,
        bottom_right: Point,
        bottom_left: Point,
    ) -> "Grid":
        """Return the same cell count placed on other corners.

        Args:
            top_left: New top left corner, in image pixels.
            top_right: New top right corner, in image pixels.
            bottom_right: New bottom right corner, in image pixels.
            bottom_left: New bottom left corner, in image pixels.

        Returns:
            A new grid with the same columns and rows.

        Raises:
            InvalidGridError: If the corners leave no room for the cells.
        """
        return replace(
            self,
            top_left=top_left,
            top_right=top_right,
            bottom_right=bottom_right,
            bottom_left=bottom_left,
        )

    def cell_center(self, row: int, col: int) -> Point:
        """Return the center of a cell on the image.

        The corners are blended, so the center follows a crooked grid.

        Args:
            row: Row of the cell, from 0 at the top.
            col: Column of the cell, from 0 at the left.

        Returns:
            The x and y of the center, in image pixels.
        """
        return self._point((col + 0.5) / self.cols, (row + 0.5) / self.rows)

    def cell_corners(self, row: int, col: int) -> tuple[Point, Point, Point, Point]:
        """Return the corners of a cell on the image.

        Args:
            row: Row of the cell, from 0 at the top.
            col: Column of the cell, from 0 at the left.

        Returns:
            Top left, top right, bottom right and bottom left, in pixels.
        """
        left, right = col / self.cols, (col + 1) / self.cols
        top, bottom = row / self.rows, (row + 1) / self.rows
        return (
            self._point(left, top),
            self._point(right, top),
            self._point(right, bottom),
            self._point(left, bottom),
        )

    def _point(self, u: float, v: float) -> Point:
        """Return a point given as shares of the width and height of the grid."""
        top = _blend(self.top_left, self.top_right, u)
        bottom = _blend(self.bottom_left, self.bottom_right, u)
        return _blend(top, bottom, v)


def _blend(start: Point, end: Point, share: float) -> Point:
    return (
        start[0] + (end[0] - start[0]) * share,
        start[1] + (end[1] - start[1]) * share,
    )
