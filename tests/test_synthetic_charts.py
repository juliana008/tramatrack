import math
from dataclasses import replace
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image

from synthetic.__main__ import main
from synthetic.cases import RegressionCase
from synthetic.files import save_image, save_scanned_pdf, save_vector_pdf
from synthetic.generator import (
    CLOSE_DISTANCE,
    FABRIC,
    MIN_DISTANCE,
    WHITE,
    ChartSpec,
    Distortion,
    Style,
    color_distance,
    generate,
    make_cells,
    make_palette,
)
from synthetic.oracle import (
    cell_accuracy,
    corner_error,
    read_colors,
    read_stitched,
    stitched,
)

SMALL = ChartSpec(rows=12, cols=15, colors=5, seed=3)
SMALL_CASE = RegressionCase("small", SMALL, Distortion(), 1.0)


def test_same_spec_gives_the_same_chart() -> None:
    distortion = Distortion(rotation_deg=2, lighting=0.3, noise_sigma=5)

    first = generate(SMALL, distortion)
    second = generate(SMALL, distortion)

    assert np.array_equal(first.image, second.image)
    assert np.array_equal(first.cells, second.cells)
    assert first.palette == second.palette


def test_another_seed_gives_another_chart() -> None:
    first = generate(SMALL)
    second = generate(replace(SMALL, seed=4))

    assert not np.array_equal(first.cells, second.cells)


@pytest.mark.parametrize("seed", range(5))
def test_cells_use_every_thread_and_leave_fabric(seed: int) -> None:
    spec = ChartSpec(rows=20, cols=25, colors=8, fabric_share=0.3, seed=seed)

    chart = generate(spec)

    assert chart.cells.shape == (20, 25)
    assert set(np.unique(chart.cells)) == {FABRIC, *range(8)}
    fabric = np.count_nonzero(chart.cells == FABRIC) / chart.cells.size
    assert 0 < fabric <= 0.3


@pytest.mark.parametrize("seed", range(5))
def test_palette_colors_are_far_apart_and_from_white(seed: int) -> None:
    palette = make_palette(12, False, np.random.default_rng(seed))

    colors = [thread.rgb for thread in palette]
    for index, color in enumerate(colors):
        assert color_distance(color, WHITE) >= MIN_DISTANCE
        for other in colors[index + 1 :]:
            assert color_distance(color, other) >= MIN_DISTANCE
    assert len({thread.symbol for thread in palette}) == 12


def test_close_colors_come_in_near_pairs() -> None:
    palette = make_palette(8, True, np.random.default_rng(0))

    colors = [thread.rgb for thread in palette]
    for first, second in zip(colors[::2], colors[1::2], strict=True):
        assert color_distance(first, second) == pytest.approx(CLOSE_DISTANCE, abs=1)
    for index in range(0, 8, 2):
        for other in colors[index + 2 :]:
            assert color_distance(colors[index], other) >= MIN_DISTANCE


def test_palette_refuses_more_colors_than_symbols() -> None:
    with pytest.raises(ValueError, match="count"):
        make_palette(100, False, np.random.default_rng(0))


def test_cells_refuse_a_grid_smaller_than_the_palette() -> None:
    with pytest.raises(ValueError, match="fewer cells"):
        make_cells(2, 2, 5, 0.3, np.random.default_rng(0))


def test_clean_cell_centers_show_the_thread_color() -> None:
    chart = generate(SMALL)

    for row in range(chart.rows):
        for col in range(chart.cols):
            x, y = chart.cell_point(row, col)
            pixel = tuple(int(v) for v in chart.image[int(y), int(x)])
            index = int(chart.cells[row, col])
            expected = WHITE if index == FABRIC else chart.palette[index].rgb
            assert pixel == expected


def test_grid_lines_run_along_the_corners() -> None:
    chart = generate(SMALL)

    for x, y in chart.corners:
        assert chart.image[int(y) - 1 : int(y) + 1, int(x) - 1 : int(x) + 1].min() == 0
    x, y = chart.cell_point(4, 10, 0.0, 0.5)
    assert chart.image[int(y), int(x)].max() == 0


def test_corners_frame_the_cells() -> None:
    chart = generate(SMALL, Distortion(rotation_deg=4))

    assert chart.cell_point(0, 0, 0, 0) == pytest.approx(tuple(chart.corners[0]))
    last = chart.cell_point(chart.rows - 1, chart.cols - 1, 1, 1)
    assert last == pytest.approx(tuple(chart.corners[2]))


def test_symbols_only_charts_are_black_on_white() -> None:
    chart = generate(replace(SMALL, style=Style.SYMBOLS))

    red, green, blue = (chart.image[..., channel] for channel in range(3))
    assert np.array_equal(red, green)
    assert np.array_equal(green, blue)
    assert chart.image.min() == 0


def test_rotation_turns_the_grid_and_keeps_the_cell_size() -> None:
    clean = generate(SMALL)
    chart = generate(SMALL, Distortion(rotation_deg=5))

    top_left, top_right = chart.corners[0], chart.corners[1]
    dx, dy = top_right - top_left
    assert math.degrees(math.atan2(-dy, dx)) == pytest.approx(5)
    assert chart.cell_px == pytest.approx(clean.cell_px)
    assert chart.image.shape[0] > clean.image.shape[0]
    assert chart.image.shape[1] > clean.image.shape[1]


@pytest.mark.parametrize(
    "distortion",
    [
        Distortion(rotation_deg=3),
        Distortion(blur_sigma=1.2),
        Distortion(jpeg_quality=30),
        Distortion(watermark="AMOSTRA"),
        Distortion(lighting=0.3),
        Distortion(noise_sigma=8),
    ],
    ids=["rotation", "blur", "jpeg", "watermark", "lighting", "noise"],
)
def test_each_distortion_changes_the_image_but_not_the_truth(
    distortion: Distortion,
) -> None:
    clean = generate(SMALL)
    chart = generate(SMALL, distortion)

    assert chart.image.shape != clean.image.shape or not np.array_equal(
        chart.image, clean.image
    )
    assert np.array_equal(chart.cells, clean.cells)
    assert chart.palette == clean.palette
    assert chart.distortion == distortion


def test_uneven_lighting_darkens_the_far_corner() -> None:
    chart = generate(SMALL, Distortion(lighting=0.4))

    page_corners = chart.image[[0, 0, -1, -1], [0, -1, 0, -1]].mean(axis=-1)
    assert page_corners.min() <= 255 * 0.6 + 2
    assert page_corners.max() > 255 * 0.6 + 20


def test_png_keeps_every_pixel(tmp_path: Path) -> None:
    chart = generate(SMALL)

    path = save_image(chart, tmp_path / "chart.png")

    with Image.open(path) as picture:
        assert np.array_equal(np.asarray(picture.convert("RGB")), chart.image)


def test_jpg_keeps_the_chart_close(tmp_path: Path) -> None:
    chart = generate(SMALL)

    path = save_image(chart, tmp_path / "chart.jpg")

    with Image.open(path) as picture:
        assert picture.format == "JPEG"
        pixels = np.asarray(picture.convert("RGB"), dtype=np.float64)
    assert np.abs(pixels - chart.image).mean() < 3


def test_scanned_pdf_holds_the_image(tmp_path: Path) -> None:
    chart = generate(SMALL, Distortion(rotation_deg=1))

    path = save_scanned_pdf(chart, tmp_path / "scan.pdf")

    with pymupdf.open(path) as document:
        assert document.page_count == 1
        (image_info,) = document[0].get_images()
        extracted = document.extract_image(image_info[0])
        assert not document[0].get_text().strip()
    assert (extracted["width"], extracted["height"]) == (
        chart.image.shape[1],
        chart.image.shape[0],
    )


@pytest.mark.parametrize("style", list(Style))
def test_vector_pdf_reads_back_like_the_chart(tmp_path: Path, style: Style) -> None:
    chart = generate(replace(SMALL, style=style))

    corners = save_vector_pdf(chart, tmp_path / "vector.pdf")

    with pymupdf.open(tmp_path / "vector.pdf") as document:
        page = document[0]
        assert not page.get_images()
        assert page.get_drawings()
        text = page.get_text()
        pixmap = page.get_pixmap(dpi=72)
    rendered = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )[..., :3]
    assert "10" in text
    page_chart = replace(chart, image=rendered.copy(), corners=corners)
    if style == Style.COLOR:
        assert cell_accuracy(chart.cells, read_colors(page_chart)) == 1.0
    else:
        assert all(thread.symbol in text for thread in chart.palette)
    if style == Style.SYMBOLS:
        found = read_stitched(page_chart)
        assert cell_accuracy(stitched(chart.cells), found) == 1.0


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("style", [Style.COLOR, Style.COLOR_SYMBOLS])
def test_reference_reader_reads_clean_charts_perfectly(seed: int, style: Style) -> None:
    chart = generate(ChartSpec(colors=10, style=style, seed=seed))

    assert cell_accuracy(chart.cells, read_colors(chart)) == 1.0


def test_cell_accuracy_counts_matching_cells() -> None:
    expected = np.array([[0, 1], [FABRIC, 2]])

    assert cell_accuracy(expected, expected) == 1.0
    assert cell_accuracy(expected, np.array([[0, 1], [2, 2]])) == 0.75


def test_cell_accuracy_refuses_other_shapes() -> None:
    with pytest.raises(ValueError, match="shape"):
        cell_accuracy(np.zeros((2, 2)), np.zeros((2, 3)))


def test_corner_error_is_the_worst_corner() -> None:
    expected = np.zeros((4, 2))
    found = expected.copy()
    found[2] = (3.0, 4.0)

    assert corner_error(expected, found) == 5.0


def test_main_writes_every_case(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("synthetic.__main__.CASES", (SMALL_CASE,))

    assert main([str(tmp_path / "out")]) == 0

    names = {path.name for path in (tmp_path / "out").iterdir()}
    assert names == {"small.png", "small.jpg", "small_scan.pdf", "small_vector.pdf"}


def test_main_asks_for_a_folder(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    assert "Usage" in capsys.readouterr().out
