import numpy as np
import pytest

from tramatrack.application.chart_import import ChartImage, ChartKind, ExactCells
from tramatrack.application.grid_detection import (
    DetectGrid,
    GridDetection,
    GridNotFoundError,
)
from tramatrack.domain.grid import Grid

GRID = Grid(
    cols=3,
    rows=2,
    top_left=(0.0, 0.0),
    top_right=(30.0, 0.0),
    bottom_right=(30.0, 20.0),
    bottom_left=(0.0, 20.0),
)
CHART = ChartImage(np.zeros((40, 50, 3), dtype=np.uint8), ChartKind.IMAGE)


class FakeDetector:
    def __init__(self, confidence: float | None) -> None:
        self.confidence = confidence
        self.seen: list[ChartImage] = []

    def detect(self, chart: ChartImage) -> GridDetection:
        self.seen.append(chart)
        if self.confidence is None:
            raise GridNotFoundError("nothing")
        return GridDetection(GRID, self.confidence)


def test_a_sure_grid_is_handed_on() -> None:
    detector = FakeDetector(0.9)

    detection = DetectGrid(detector).run(CHART)

    assert detection == GridDetection(GRID, 0.9)
    assert detector.seen == [CHART]


def test_a_doubtful_grid_counts_as_not_found() -> None:
    with pytest.raises(GridNotFoundError):
        DetectGrid(FakeDetector(0.3)).run(CHART)


def test_the_least_confidence_can_be_chosen() -> None:
    detection = DetectGrid(FakeDetector(0.3), min_confidence=0.2).run(CHART)

    assert detection.confidence == 0.3


def test_no_grid_is_reported() -> None:
    with pytest.raises(GridNotFoundError):
        DetectGrid(FakeDetector(None)).run(CHART)


def test_the_grid_of_a_vector_drawing_is_taken_as_it_is() -> None:
    exact = ExactCells(GRID, np.zeros((2, 3, 3), dtype=np.uint8))
    chart = ChartImage(CHART.pixels, ChartKind.VECTOR_PDF, exact=exact)
    detector = FakeDetector(None)

    detection = DetectGrid(detector).run(chart)

    assert detection == GridDetection(GRID, 1.0)
    assert detector.seen == []
