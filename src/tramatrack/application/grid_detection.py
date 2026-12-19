"""Automatic detection of the grid of a chart (RF06)."""

from dataclasses import dataclass
from typing import Protocol

from tramatrack.application.chart_import import ChartImage
from tramatrack.domain.grid import Grid

MIN_CONFIDENCE = 0.5
"""Below this confidence the grid counts as not found, never as found."""
EXACT_CONFIDENCE = 1.0
"""Confidence in a grid read from the drawing of a vector file."""


@dataclass(frozen=True)
class GridDetection:
    """A grid found on a chart and how sure the detector is about it.

    Attributes:
        grid: Columns, rows and corners of the grid.
        confidence: From 0 (a guess) to 1 (every line where it should be).
    """

    grid: Grid
    confidence: float


class GridNotFoundError(Exception):
    """No grid could be found on the chart, or not with enough certainty.

    Attributes:
        guess: The doubtful grid, when one was found. It is never used as
            found, only as a place to start adjusting by hand (RF08).
    """

    def __init__(self, message: str = "", guess: Grid | None = None) -> None:
        """Keep the doubtful grid, if any.

        Args:
            message: What went wrong.
            guess: The grid found with too little confidence.
        """
        super().__init__(message)
        self.guess = guess


class GridDetector(Protocol):
    """Finds the grid lines of a chart image (ADR 001)."""

    def detect(self, chart: ChartImage) -> GridDetection:
        """Find the grid of a chart.

        Args:
            chart: The chart as pixels.

        Returns:
            The grid found and the confidence in it.

        Raises:
            GridNotFoundError: If there is nothing that looks like a grid.
        """
        ...


class DetectGrid:
    """Use case: find the grid of an imported chart without help."""

    def __init__(
        self, detector: GridDetector, min_confidence: float = MIN_CONFIDENCE
    ) -> None:
        """Use a detector and the least confidence to accept its answer.

        Args:
            detector: What finds the grid lines.
            min_confidence: Answers below it count as no grid found.
        """
        self._detector = detector
        self._min_confidence = min_confidence

    def run(self, chart: ChartImage) -> GridDetection:
        """Find the grid of a chart.

        A doubtful grid is never handed on as found: the person is asked to
        give the size or the corners instead (RF07, RF08). The grid of a
        vector drawing is read from the file, with full confidence (RF16).

        Args:
            chart: The imported chart.

        Returns:
            The grid, with enough confidence.

        Raises:
            GridNotFoundError: If no grid was found, or the one found is too
                doubtful.
        """
        if chart.exact is not None:
            return GridDetection(chart.exact.grid, EXACT_CONFIDENCE)
        if chart.vector_grid is not None:
            return GridDetection(chart.vector_grid, EXACT_CONFIDENCE)
        detection = self._detector.detect(chart)
        if detection.confidence < self._min_confidence:
            msg = f"Grid found with low confidence {detection.confidence:.2f}"
            raise GridNotFoundError(msg, guess=detection.grid)
        return detection
