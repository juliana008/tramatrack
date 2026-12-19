from pathlib import Path

import cv2
import numpy as np
import numpy.typing as npt
import pytest

from synthetic.files import save_scanned_pdf, save_vector_pdf
from synthetic.generator import ChartSpec, Distortion, Style, SyntheticChart, generate
from synthetic.oracle import corner_error
from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.application.grid_detection import (
    DetectGrid,
    GridDetection,
    GridNotFoundError,
)
from tramatrack.infrastructure.opencv_grid_detector import OpenCvGridDetector
from tramatrack.infrastructure.pdf_reader import RENDER_DPI, PdfChartReader

MAX_CORNER_ERROR_PX = 1.5


def _detect(pixels: npt.NDArray[np.uint8]) -> GridDetection:
    return DetectGrid(OpenCvGridDetector()).run(ChartImage(pixels, ChartKind.IMAGE))


def _corners(detection: GridDetection) -> npt.NDArray[np.float64]:
    return np.array(detection.grid.corners, dtype=np.float64)


def _assert_found(
    detection: GridDetection,
    chart: SyntheticChart,
    corners: npt.NDArray[np.float64] | None = None,
) -> None:
    expected = chart.corners if corners is None else corners
    assert (detection.grid.cols, detection.grid.rows) == (chart.cols, chart.rows)
    assert corner_error(expected, _corners(detection)) <= MAX_CORNER_ERROR_PX


def test_finds_the_grid_of_a_clean_chart() -> None:
    chart = generate(ChartSpec(rows=12, cols=15, seed=3))

    detection = _detect(chart.image)

    _assert_found(detection, chart)
    assert detection.grid.cell_width == pytest.approx(16.0, abs=0.1)
    assert detection.confidence >= 0.8


@pytest.mark.parametrize("degrees", [-7.0, -2.5, 4.0, 8.0])
def test_follows_a_tilted_page(degrees: float) -> None:
    chart = generate(ChartSpec(rows=20, cols=25, seed=4), Distortion(degrees))

    _assert_found(_detect(chart.image), chart)


def test_grid_size_is_not_the_bold_lines() -> None:
    chart = generate(ChartSpec(rows=40, cols=50, cell_px=12, seed=5))

    detection = _detect(chart.image)

    _assert_found(detection, chart)
    assert detection.grid.cell_width == pytest.approx(12.0, abs=0.1)


def test_reads_a_vector_pdf(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=25, cols=30, seed=6))
    points = save_vector_pdf(chart, tmp_path / "grafico.pdf")
    image = PdfChartReader().read(tmp_path / "grafico.pdf")

    detection = OpenCvGridDetector().detect(image)

    scale = RENDER_DPI / 72
    assert (detection.grid.cols, detection.grid.rows) == (30, 25)
    assert corner_error(points * scale, _corners(detection)) <= 2 * scale


def test_reads_a_scanned_pdf(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=25, cols=30, seed=7), Distortion(1.5))
    save_scanned_pdf(chart, tmp_path / "scan.pdf")
    image = PdfChartReader().read(tmp_path / "scan.pdf")

    _assert_found(DetectGrid(OpenCvGridDetector()).run(image), chart)


def test_shrinks_a_huge_chart_and_gives_corners_in_its_pixels() -> None:
    chart = generate(ChartSpec(rows=150, cols=200, cell_px=20, colors=4, seed=8))
    assert max(chart.image.shape) > 3000

    detection = _detect(chart.image)

    assert (detection.grid.cols, detection.grid.rows) == (200, 150)
    assert corner_error(chart.corners, _corners(detection)) <= 3.0


@pytest.mark.parametrize("legend_row_px", [16, 24, 32])
def test_leaves_out_a_legend_and_a_title(legend_row_px: int) -> None:
    chart = generate(ChartSpec(rows=30, cols=40, seed=9))
    height, width = chart.image.shape[:2]
    page = np.full((height + 120, width + 340, 3), 255, dtype=np.uint8)
    page[100 : 100 + height, :width] = chart.image
    cv2.putText(page, "Pattern title", (60, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 0, 2)
    left, top = width + 20, 140
    for row in range(12):
        y = top + row * legend_row_px
        cv2.line(page, (left, y), (left + 300, y), (90, 90, 90), 1)
        cv2.putText(
            page,
            f"DMC {310 + row} cor {row}",
            (left + 8, y + legend_row_px - 5),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            0,
            1,
        )
    cv2.line(page, (left, top), (left, top + 11 * legend_row_px), (90, 90, 90), 1)

    detection = _detect(page)

    _assert_found(detection, chart, chart.corners + np.array([0.0, 100.0]))


@pytest.mark.parametrize("style", list(Style))
def test_works_for_every_chart_style(style: Style) -> None:
    chart = generate(ChartSpec(rows=18, cols=22, style=style, seed=10))

    _assert_found(_detect(chart.image), chart)


def _blank() -> npt.NDArray[np.uint8]:
    return np.full((400, 500, 3), 255, dtype=np.uint8)


def _noise() -> npt.NDArray[np.uint8]:
    rng = np.random.default_rng(0)
    return rng.integers(0, 256, (400, 500, 3)).astype(np.uint8)


def _text() -> npt.NDArray[np.uint8]:
    page = _blank()
    for line in range(14):
        cv2.putText(
            page,
            "Lorem ipsum dolor sit amet",
            (20, 30 + line * 25),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            0,
            1,
        )
    return page


def _photo() -> npt.NDArray[np.uint8]:
    rng = np.random.default_rng(1)
    page = _blank()
    for _ in range(40):
        center = (int(rng.integers(0, 500)), int(rng.integers(0, 400)))
        color = tuple(int(value) for value in rng.integers(0, 255, 3))
        cv2.circle(page, center, int(rng.integers(5, 60)), color, -1)
    return page


def _stripes() -> npt.NDArray[np.uint8]:
    page = _blank()
    page[::12] = 0
    return page


@pytest.mark.parametrize("make", [_blank, _noise, _text, _photo, _stripes])
def test_finds_no_grid_where_there_is_none(make: object) -> None:
    assert callable(make)

    with pytest.raises(GridNotFoundError):
        _detect(make())


def _random_charts(count: int) -> list[SyntheticChart]:
    rng = np.random.default_rng(2026)
    charts = []
    for index in range(count):
        spec = ChartSpec(
            rows=int(rng.integers(10, 60)),
            cols=int(rng.integers(10, 70)),
            cell_px=int(rng.integers(9, 22)),
            colors=int(rng.integers(2, 12)),
            style=list(Style)[index % 3],
            seed=1000 + index,
        )
        distortion = Distortion(
            rotation_deg=float(rng.uniform(-4, 4)),
            blur_sigma=float(rng.choice([0.0, 0.8])),
            jpeg_quality=int(rng.choice([95, 75, 50])),
            watermark=str(rng.choice(["", "AMOSTRA"])) or None,
            lighting=float(rng.choice([0.0, 0.25])),
            noise_sigma=float(rng.choice([0.0, 6.0])),
        )
        charts.append(generate(spec, distortion))
    return charts


def test_never_hands_on_a_wrong_grid() -> None:
    right = 0
    for chart in _random_charts(24):
        try:
            detection = _detect(chart.image)
        except GridNotFoundError:
            continue
        _assert_found(detection, chart)
        right += 1

    assert right >= 21


def _tiles(
    rows: int, cols: int, cell: int, margin: int, seed: int
) -> npt.NDArray[np.uint8]:
    """Colored squares with a light gap between them, and no lines on paper."""
    rng = np.random.default_rng(seed)
    palette = np.array(
        [[240, 200, 120], [200, 150, 90], [130, 130, 130], [220, 160, 170]]
    )
    image = np.full(
        (rows * cell + 2 * margin, cols * cell + 2 * margin, 3), 255, np.uint8
    )
    yy, xx = np.mgrid[:rows, :cols]
    inside = ((yy - rows / 2) / (rows / 2)) ** 2 + (
        (xx - cols / 2) / (cols / 2)
    ) ** 2 < 1.1
    for row, col in zip(*np.nonzero(inside), strict=True):
        top, left = margin + row * cell, margin + col * cell
        color = palette[rng.integers(len(palette))]
        image[top + 1 : top + cell - 1, left + 1 : left + cell - 1] = color
    return image


def test_finds_squares_drawn_without_lines_up_to_the_outer_cells() -> None:
    image = _tiles(rows=24, cols=30, cell=15, margin=60, seed=1)

    detection = _detect(image)

    assert (detection.grid.cols, detection.grid.rows) == (30, 24)
    assert np.allclose(detection.grid.top_left, (60, 60), atol=1.5)


def test_finds_a_grid_cropped_at_the_image_edge() -> None:
    chart = generate(ChartSpec(rows=30, cols=30, cell_px=12, margin_px=40, seed=9))
    # Cut through the outer cells, so the lines run off the image and almost a
    # whole cell lies past the first and last lines, as in a cropped picture.
    start, end = 40 + 12 - 11, 40 + 29 * 12 + 11
    crop = np.ascontiguousarray(chart.image[start:end, start:end])

    detection = _detect(crop)

    assert (detection.grid.cols, detection.grid.rows) == (28, 28)


def test_a_doubtful_grid_is_kept_as_a_guess() -> None:
    image = _tiles(rows=12, cols=12, cell=15, margin=30, seed=2)
    image[:, ::7] = 0  # stray lines that do not fit the cells

    try:
        DetectGrid(OpenCvGridDetector(), min_confidence=1.01).run(
            ChartImage(image, ChartKind.IMAGE)
        )
    except GridNotFoundError as error:
        assert error.guess is not None
    else:
        raise AssertionError("A grid below the confidence must not be found")
