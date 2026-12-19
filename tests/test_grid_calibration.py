import numpy as np
import pytest

from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.application.grid_calibration import CalibrateGrid
from tramatrack.domain.grid import Grid, InvalidGridError

CHART = ChartImage(np.zeros((40, 50, 3), dtype=np.uint8), ChartKind.IMAGE)
CORNERS = ((5.0, 5.0), (35.0, 6.0), (36.0, 25.0), (4.0, 24.0))


def test_the_corners_and_count_are_used() -> None:
    grid = CalibrateGrid().run(CHART, 30, 20, CORNERS)

    assert (grid.cols, grid.rows) == (30, 20)
    assert grid.corners == CORNERS


def test_a_corner_outside_the_image_is_refused() -> None:
    bad = (CORNERS[0], CORNERS[1], (60.0, 25.0), CORNERS[3])

    with pytest.raises(InvalidGridError):
        CalibrateGrid().run(CHART, 30, 20, bad)


def test_corners_out_of_order_are_refused() -> None:
    bad = (CORNERS[1], CORNERS[0], CORNERS[2], CORNERS[3])

    with pytest.raises(InvalidGridError):
        CalibrateGrid().run(CHART, 30, 20, bad)


def test_a_count_without_cells_is_refused() -> None:
    with pytest.raises(InvalidGridError):
        CalibrateGrid().run(CHART, 0, 20, CORNERS)


def test_with_corners_keeps_the_count() -> None:
    grid = Grid(3, 2, (0.0, 0.0), (9.0, 0.0), (9.0, 6.0), (0.0, 6.0))

    moved = grid.with_corners(*CORNERS)

    assert (moved.cols, moved.rows) == (3, 2)
    assert moved.corners == CORNERS
