import pytest

from tramatrack.domain.grid import Grid, InvalidGridError


def _square_grid(cols: int = 4, rows: int = 2, cell: float = 10.0) -> Grid:
    width, height = cols * cell, rows * cell
    return Grid(
        cols=cols,
        rows=rows,
        top_left=(5.0, 7.0),
        top_right=(5.0 + width, 7.0),
        bottom_right=(5.0 + width, 7.0 + height),
        bottom_left=(5.0, 7.0 + height),
    )


def test_size_and_cells_of_a_straight_grid() -> None:
    grid = _square_grid()

    assert grid.width == pytest.approx(40.0)
    assert grid.height == pytest.approx(20.0)
    assert grid.cell_width == pytest.approx(10.0)
    assert grid.cell_height == pytest.approx(10.0)
    assert grid.cell_count == 8
    assert grid.corners == (
        (5.0, 7.0),
        (45.0, 7.0),
        (45.0, 27.0),
        (5.0, 27.0),
    )


def test_cell_center_of_a_straight_grid() -> None:
    grid = _square_grid()

    assert grid.cell_center(0, 0) == pytest.approx((10.0, 12.0))
    assert grid.cell_center(1, 3) == pytest.approx((40.0, 22.0))


def test_cell_center_follows_a_crooked_grid() -> None:
    grid = Grid(
        cols=2,
        rows=2,
        top_left=(0.0, 0.0),
        top_right=(20.0, 2.0),
        bottom_right=(18.0, 22.0),
        bottom_left=(-2.0, 20.0),
    )

    assert grid.cell_center(0, 0) == pytest.approx((4.5, 5.5))
    assert grid.cell_center(1, 1) == pytest.approx((13.5, 16.5))


def test_cell_corners_of_a_straight_grid() -> None:
    grid = _square_grid()

    corners = [value for point in grid.cell_corners(1, 3) for value in point]

    assert corners == pytest.approx([35.0, 17.0, 45.0, 17.0, 45.0, 27.0, 35.0, 27.0])


@pytest.mark.parametrize(("cols", "rows"), [(0, 3), (3, 0), (-1, 2)])
def test_a_grid_needs_cells(cols: int, rows: int) -> None:
    with pytest.raises(InvalidGridError):
        _square_grid(cols, rows)


def test_a_grid_needs_room_for_its_cells() -> None:
    point = (3.0, 3.0)

    with pytest.raises(InvalidGridError):
        Grid(
            cols=2,
            rows=2,
            top_left=point,
            top_right=point,
            bottom_right=point,
            bottom_left=point,
        )
