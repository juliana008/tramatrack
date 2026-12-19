"""Grid corners and count adjusted by hand when detection fails (RF08)."""

from tramatrack.application.chart_import import ChartImage
from tramatrack.domain.grid import Grid, InvalidGridError, Point


class CalibrateGrid:
    """Use case: place a grid on a chart from corners the person chose."""

    def run(
        self,
        chart: ChartImage,
        cols: int,
        rows: int,
        corners: tuple[Point, Point, Point, Point],
    ) -> Grid:
        """Build the grid the person calibrated.

        Args:
            chart: The imported chart.
            cols: Number of columns, as informed.
            rows: Number of rows, as informed.
            corners: Top left, top right, bottom right and bottom left
                corners, in image pixels.

        Returns:
            The calibrated grid.

        Raises:
            InvalidGridError: If a corner is outside the image, the corners
                are out of order or the count has no cells.
        """
        for x, y in corners:
            if not (0 <= x <= chart.width and 0 <= y <= chart.height):
                msg = f"The corner ({x}, {y}) is outside the chart image"
                raise InvalidGridError(msg)
        top_left, top_right, bottom_right, bottom_left = corners
        if not _is_convex_clockwise(corners):
            msg = "The corners must go clockwise from the top left"
            raise InvalidGridError(msg)
        return Grid(cols, rows, top_left, top_right, bottom_right, bottom_left)


def _is_convex_clockwise(corners: tuple[Point, Point, Point, Point]) -> bool:
    # Image y grows downward, so a clockwise turn has a positive cross product.
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = (
            corners[i],
            corners[(i + 1) % 4],
            corners[(i + 2) % 4],
        )
        if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) <= 0:
            return False
    return True
