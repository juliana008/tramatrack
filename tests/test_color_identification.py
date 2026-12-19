from dataclasses import replace

import numpy as np
import pytest

from tramatrack.application.chart_import import (
    CellCode,
    ChartImage,
    ChartKind,
    ExactCells,
    ExactHalf,
)
from tramatrack.application.color_identification import (
    CellSamples,
    ColorReading,
    IdentifyColors,
    exact_colors,
)
from tramatrack.domain.colors import CellDoubt, ChartColors, Sensitivity
from tramatrack.domain.grid import Grid
from tramatrack.domain.legend import LegendEntry

GRID = Grid(2, 1, (0.0, 0.0), (20.0, 0.0), (20.0, 10.0), (0.0, 10.0))
CHART = ChartImage(np.zeros((10, 20, 3), dtype=np.uint8), ChartKind.IMAGE)
SAMPLES = CellSamples(np.zeros((1, 3, 3)))
RED = (200, 30, 40)
WHITE = (255, 255, 255)


class FakeReader:
    def __init__(self) -> None:
        self.sampled: list[tuple[ChartImage, Grid]] = []
        self.tolerances: list[float] = []

    def sample(self, chart: ChartImage, grid: Grid) -> CellSamples:
        self.sampled.append((chart, grid))
        return SAMPLES

    def group(self, samples: CellSamples, tolerance: float) -> ChartColors:
        assert samples is SAMPLES
        self.tolerances.append(tolerance)
        return ChartColors((RED, WHITE), ((0, 1, 1),))


def test_reads_the_cells_and_groups_with_the_default_sensitivity() -> None:
    reader = FakeReader()

    reading = IdentifyColors(reader).run(CHART, GRID)

    assert reader.sampled == [(CHART, GRID)]
    assert reader.tolerances == [pytest.approx(Sensitivity().tolerance)]
    assert reading.samples is SAMPLES
    assert reading.sensitivity == Sensitivity()


def test_colors_come_most_used_first() -> None:
    reading = IdentifyColors(FakeReader()).run(CHART, GRID)

    assert reading.colors.palette == (WHITE, RED)
    assert reading.colors.cells == ((1, 0, 0),)


def test_the_sensitivity_can_be_chosen() -> None:
    reader = FakeReader()

    reading = IdentifyColors(reader).run(CHART, GRID, Sensitivity(9))

    assert reader.tolerances == [pytest.approx(Sensitivity(9).tolerance)]
    assert reading.sensitivity == Sensitivity(9)


def test_regroup_does_not_read_the_cells_again() -> None:
    reader = FakeReader()
    use_case = IdentifyColors(reader)
    first = use_case.run(CHART, GRID)

    again = use_case.regroup(first, Sensitivity(2))

    assert len(reader.sampled) == 1
    assert reader.tolerances[-1] == pytest.approx(Sensitivity(2).tolerance)
    assert again.sensitivity == Sensitivity(2)
    assert again.samples is first.samples


def test_regroup_with_the_same_sensitivity_changes_nothing() -> None:
    reader = FakeReader()
    use_case = IdentifyColors(reader)
    first = use_case.run(CHART, GRID)

    assert use_case.regroup(first, Sensitivity()) is first
    assert len(reader.tolerances) == 1


def test_samples_know_their_size() -> None:
    samples = CellSamples(np.zeros((4, 7, 3)))

    assert (samples.rows, samples.cols) == (4, 7)
    assert isinstance(
        ColorReading(samples, Sensitivity(), ChartColors((RED,), ((0,),))),
        ColorReading,
    )


def _vector_chart() -> ChartImage:
    rgb = np.array([[RED, WHITE]], dtype=np.uint8)
    return ChartImage(CHART.pixels, ChartKind.VECTOR_PDF, exact=ExactCells(GRID, rgb))


def test_the_cells_of_a_vector_drawing_are_not_read_from_the_pixels() -> None:
    reader = FakeReader()

    reading = IdentifyColors(reader).run(_vector_chart(), GRID)

    assert reader.sampled == []
    assert reader.tolerances == []
    assert reading.exact
    assert np.array_equal(reading.samples.rgb, [[RED, WHITE]])
    assert reading.colors.cells == ((0, 1),)


def test_each_exact_color_stays_its_own_and_none_is_in_doubt() -> None:
    near = (201, 30, 40)
    rgb = np.array([[RED, RED, near], [WHITE, RED, WHITE]], dtype=np.uint8)
    grid = Grid(3, 2, (0.0, 0.0), (30.0, 0.0), (30.0, 20.0), (0.0, 20.0))
    chart = ChartImage(CHART.pixels, ChartKind.VECTOR_PDF, exact=ExactCells(grid, rgb))

    reading = IdentifyColors(FakeReader()).run(chart, grid, Sensitivity(1))

    assert reading.colors.palette == (RED, WHITE, near)
    assert reading.colors.cells == ((0, 0, 2), (1, 0, 1))
    assert reading.colors.doubts == ()


def test_the_sensitivity_does_not_regroup_exact_colors() -> None:
    reader = FakeReader()
    use_case = IdentifyColors(reader)
    first = use_case.run(_vector_chart(), GRID)

    assert use_case.regroup(first, Sensitivity(1)) is first
    assert reader.tolerances == []


def test_a_grid_changed_by_hand_reads_the_pixels_again() -> None:
    reader = FakeReader()
    other = GRID.with_size(4, 2)

    reading = IdentifyColors(reader).run(_vector_chart(), other)

    assert len(reader.sampled) == 1
    assert reader.sampled[0][1] == other
    assert not reading.exact


def test_half_stitches_join_the_palette_and_are_counted_apart() -> None:
    rgb = np.full((2, 2, 3), 255, dtype=np.uint8)
    halves = (ExactHalf(0, 0, (255, 0, 0)), ExactHalf(0, 0, (0, 0, 255)))

    colors = exact_colors(rgb, halves).by_use()

    assert colors.palette[0] == (255, 255, 255)
    assert sorted(colors.palette[1:]) == [(0, 0, 255), (255, 0, 0)]
    assert colors.counts[0] == 4
    assert colors.half_counts == (0, 1, 1)


def _coded_chart(codes: tuple[CellCode, ...]) -> ChartImage:
    rgb = np.array([[RED, WHITE]], dtype=np.uint8)
    return ChartImage(
        CHART.pixels,
        ChartKind.VECTOR_PDF,
        exact=ExactCells(GRID, rgb, codes=codes),
        legend=(LegendEntry(RED, "DMC", "310"), LegendEntry(WHITE, "DMC", "B5200")),
    )


def test_a_printed_code_naming_another_color_puts_the_cell_in_doubt() -> None:
    chart = _coded_chart((CellCode(0, 0, "B5200"),))

    colors = IdentifyColors(FakeReader()).run(chart, GRID).colors

    assert colors.palette == (RED, WHITE)
    assert colors.doubts == (CellDoubt(0, 0, 1),)


def test_a_printed_code_that_agrees_or_is_no_code_leaves_the_cells_alone() -> None:
    chart = _coded_chart((CellCode(0, 0, "310"), CellCode(0, 1, "A")))

    assert IdentifyColors(FakeReader()).run(chart, GRID).colors.doubts == ()


def test_a_code_of_two_lines_or_of_no_chart_color_says_nothing() -> None:
    chart = _coded_chart((CellCode(0, 0, "B5200"),))
    twice = replace(
        chart, legend=(*chart.legend, LegendEntry((0, 0, 255), "Anchor", "B5200"))
    )
    far = replace(chart, legend=(LegendEntry((0, 0, 255), "DMC", "B5200"),))

    assert IdentifyColors(FakeReader()).run(twice, GRID).colors.doubts == ()
    assert IdentifyColors(FakeReader()).run(far, GRID).colors.doubts == ()
