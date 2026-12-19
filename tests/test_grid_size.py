import numpy as np
import pytest

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.application.grid_detection import GridDetection, GridNotFoundError
from tramatrack.application.grid_size import ApplyGridSize
from tramatrack.domain.grid import Grid, InvalidGridError

CHART = ChartImage(np.zeros((40, 50, 3), dtype=np.uint8), ChartKind.IMAGE)
FOUND = Grid(3, 2, (5.0, 5.0), (35.0, 5.0), (35.0, 25.0), (5.0, 25.0))


class FakeDetector:
    def __init__(self, grid: Grid | None) -> None:
        self.grid = grid

    def detect(self, chart: ChartImage) -> GridDetection:
        if self.grid is None:
            raise GridNotFoundError("nothing")
        return GridDetection(self.grid, 0.2)


def test_the_size_corrects_the_count_and_keeps_the_corners() -> None:
    grid = ApplyGridSize(FakeDetector(FOUND)).run(CHART, 50, 40)

    assert (grid.cols, grid.rows) == (50, 40)
    assert grid.corners == FOUND.corners


def test_without_a_detected_grid_the_whole_image_is_used() -> None:
    grid = ApplyGridSize(FakeDetector(None)).run(CHART, 10, 8)

    assert (grid.cols, grid.rows) == (10, 8)
    assert grid.top_left == (0.0, 0.0)
    assert grid.bottom_right == (50.0, 40.0)


@pytest.mark.parametrize(("cols", "rows"), [(0, 5), (5, 0), (-1, 5)])
def test_a_size_without_cells_is_refused(cols: int, rows: int) -> None:
    with pytest.raises(InvalidGridError):
        ApplyGridSize(FakeDetector(FOUND)).run(CHART, cols, rows)


def test_with_size_leaves_the_original_unchanged() -> None:
    other = FOUND.with_size(7, 9)

    assert (FOUND.cols, FOUND.rows) == (3, 2)
    assert (other.cols, other.rows) == (7, 9)
