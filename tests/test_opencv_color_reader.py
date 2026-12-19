import math

import numpy as np
import pytest

from synthetic.cases import CASES, RegressionCase
from synthetic.generator import (
    FABRIC,
    WHITE,
    ChartSpec,
    Distortion,
    Style,
    SyntheticChart,
    generate,
)
from synthetic.oracle import grouping_accuracy
from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.application.color_identification import ColorReading, IdentifyColors
from tramatrack.domain.colors import MAX_SENSITIVITY, MIN_SENSITIVITY, Sensitivity
from tramatrack.domain.grid import Grid
from tramatrack.infrastructure.opencv_color_reader import OpenCvColorReader

CLOSE_COLORS_LEVEL = 8
"""Near shades of one thread need a sensitivity above the default."""
COLOR_CASES = [case for case in CASES if case.spec.style != Style.SYMBOLS]
EXACT_CASES = [
    case.name
    for case in COLOR_CASES
    if not case.spec.close_colors
    and not case.distortion.watermark
    and case.name != "phone_photo"
]
MAX_RGB_ERROR = 6.0


def _grid(chart: SyntheticChart) -> Grid:
    tl, tr, br, bl = ((float(x), float(y)) for x, y in chart.corners)
    return Grid(chart.cols, chart.rows, tl, tr, br, bl)


def _read(chart: SyntheticChart, level: int | None = None) -> ColorReading:
    sensitivity = None if level is None else Sensitivity(level)
    return IdentifyColors(OpenCvColorReader()).run(
        ChartImage(chart.image, ChartKind.IMAGE), _grid(chart), sensitivity
    )


def _accuracy(chart: SyntheticChart, reading: ColorReading) -> float:
    return grouping_accuracy(chart.cells, np.array(reading.colors.cells))


def _thread_count(chart: SyntheticChart) -> int:
    fabric = 1 if (chart.cells == FABRIC).any() else 0
    return len(chart.palette) + fabric


def test_finds_every_color_of_a_clean_chart() -> None:
    chart = generate(ChartSpec(rows=12, cols=15, seed=3))

    reading = _read(chart)

    assert len(reading.colors.palette) == _thread_count(chart)
    assert _accuracy(chart, reading) == 1.0
    truth = [WHITE, *(thread.rgb for thread in chart.palette)]
    for rgb in reading.colors.palette:
        assert min(math.dist(rgb, known) for known in truth) <= MAX_RGB_ERROR


def test_the_fabric_is_one_more_color_and_counts_are_right() -> None:
    chart = generate(ChartSpec(rows=10, cols=10, colors=3, seed=21))

    colors = _read(chart).colors

    fabric = colors.palette.index(
        min(colors.palette, key=lambda c: math.dist(c, WHITE))
    )
    assert math.dist(colors.palette[fabric], WHITE) <= MAX_RGB_ERROR
    assert colors.counts[fabric] == int((chart.cells == FABRIC).sum())
    assert sum(colors.counts) == chart.rows * chart.cols
    assert list(colors.counts) == sorted(colors.counts, reverse=True)


@pytest.mark.parametrize("case", COLOR_CASES, ids=[case.name for case in COLOR_CASES])
def test_reaches_the_floor_of_the_regression_suite(case: RegressionCase) -> None:
    chart = case.generate()
    level = CLOSE_COLORS_LEVEL if case.spec.close_colors else None

    reading = _read(chart, level)

    accuracy = _accuracy(chart, reading)
    assert accuracy >= case.min_accuracy, f"{case.name}: {accuracy:.4f}"
    if case.name in EXACT_CASES:
        assert len(reading.colors.palette) == _thread_count(chart)


def test_near_shades_need_a_higher_sensitivity() -> None:
    chart = next(case for case in CASES if case.name == "close_colors").generate()
    reader = IdentifyColors(OpenCvColorReader())
    first = _read(chart)

    counts = [
        len(reader.regroup(first, Sensitivity(level)).colors.palette)
        for level in range(MIN_SENSITIVITY, MAX_SENSITIVITY + 1)
    ]

    assert counts == sorted(counts)
    assert counts[0] < _thread_count(chart) == counts[-1]


def test_evens_out_a_dim_corner() -> None:
    chart = generate(ChartSpec(rows=20, cols=25, seed=31), Distortion(lighting=0.45))

    reading = _read(chart)

    assert len(reading.colors.palette) == _thread_count(chart)
    assert _accuracy(chart, reading) == 1.0


def test_reads_a_chart_without_margins() -> None:
    chart = generate(ChartSpec(rows=12, cols=12, margin_px=0, seed=41))

    reading = _read(chart)

    assert len(reading.colors.palette) == _thread_count(chart)
    assert _accuracy(chart, reading) == 1.0


def test_a_chart_of_one_color_has_one_color() -> None:
    pixels = np.full((60, 80, 3), (30, 90, 160), dtype=np.uint8)
    grid = Grid(8, 6, (0.0, 0.0), (80.0, 0.0), (80.0, 60.0), (0.0, 60.0))

    colors = (
        IdentifyColors(OpenCvColorReader())
        .run(ChartImage(pixels, ChartKind.IMAGE), grid)
        .colors
    )

    assert colors.palette == ((30, 90, 160),)
    assert colors.counts == (48,)
