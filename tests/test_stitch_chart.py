import pytest

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, HalfStitch
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import (
    ChartColor,
    InvalidStitchChartError,
    StitchChart,
)

RED = (200, 30, 30)
BLUE = (30, 30, 200)


def make_grid(cols: int = 3, rows: int = 2) -> Grid:
    return Grid(cols, rows, (0, 0), (30, 0), (30, 20), (0, 20))


def test_the_cells_must_fill_the_grid() -> None:
    colors = (ChartColor("Cor 1", RED, "♥"),)

    with pytest.raises(InvalidStitchChartError):
        StitchChart(make_grid(), colors, ((0, 0, 0),))
    with pytest.raises(InvalidStitchChartError):
        StitchChart(make_grid(), colors, ((0, 0, 0), (0, 0)))


def test_a_cell_must_point_to_a_color_of_the_list() -> None:
    colors = (ChartColor("Cor 1", RED, "♥"),)

    with pytest.raises(InvalidStitchChartError):
        StitchChart(make_grid(), colors, ((0, 0, 1), (0, 0, 0)))


def test_a_half_stitch_must_fit_the_chart() -> None:
    colors = (ChartColor("Cor 1", RED, "♥"),)
    cells = ((0, 0, 0), (0, 0, 0))

    with pytest.raises(InvalidStitchChartError):
        StitchChart(make_grid(), colors, cells, (HalfStitch(2, 0, 0),))
    with pytest.raises(InvalidStitchChartError):
        StitchChart(make_grid(), colors, cells, (HalfStitch(0, 0, 1),))


def test_it_keeps_the_edits_the_person_made_to_the_color_list() -> None:
    found = ChartColors(
        palette=(RED, BLUE),
        cells=((0, 1, 1), (0, 0, 1)),
        halves=(HalfStitch(0, 0, 1),),
    )
    colors = ColorList.of(found).rename(0, "Vermelho").set_fabric(1, True)

    chart = StitchChart.from_color_list(make_grid(), colors)

    assert chart.cells == ((0, 1, 1), (0, 0, 1))
    assert chart.halves == (HalfStitch(0, 0, 1),)
    assert [c.name for c in chart.colors] == ["Vermelho", "Cor 2"]
    assert [c.fabric for c in chart.colors] == [False, True]
    assert chart.colors[0].rgb == RED
    assert chart.colors[0].symbol != chart.colors[1].symbol


def test_a_merged_list_points_cells_to_the_merged_colors() -> None:
    found = ChartColors(palette=(RED, BLUE, RED), cells=((0, 1, 2), (2, 1, 0)))
    colors = ColorList.of(found).merge([0, 2])

    chart = StitchChart.from_color_list(make_grid(), colors)

    assert len(chart.colors) == 2
    assert chart.cells[0][0] == chart.cells[0][2] == chart.cells[1][0]
