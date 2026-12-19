"""Grid size given by the person, to guide or correct the detection (RF07)."""

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.grid_detection import GridDetector, GridNotFoundError
from tramatrack.domain.grid import Grid


class ApplyGridSize:
    """Use case: build the grid of a chart from the size the person gave."""

    def __init__(self, detector: GridDetector) -> None:
        """Use a detector to find where the grid lies on the chart.

        Args:
            detector: What finds the grid lines.
        """
        self._detector = detector

    def run(self, chart: ChartImage, cols: int, rows: int) -> Grid:
        """Give a chart the grid size the person informed.

        The size wins over what the detector counted. The corners come from
        the detector when it finds the grid, even with doubt, since only the
        count is being corrected. Otherwise the whole image is used as a
        first guess, to be adjusted by hand (RF08).

        Args:
            chart: The imported chart.
            cols: Number of columns, as informed.
            rows: Number of rows, as informed.

        Returns:
            The grid with the informed size.

        Raises:
            InvalidGridError: If the size has no cells.
        """
        try:
            found = self._detector.detect(chart).grid
        except GridNotFoundError:
            width, height = float(chart.width), float(chart.height)
            found = Grid(
                cols=1,
                rows=1,
                top_left=(0.0, 0.0),
                top_right=(width, 0.0),
                bottom_right=(width, height),
                bottom_left=(0.0, height),
            )
        return found.with_size(cols, rows)
