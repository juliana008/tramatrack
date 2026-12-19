import io
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf
import pytest
from PIL import Image

from synthetic.generator import ChartSpec, generate
from tramatrack.application.chart_import import (
    ChartFileError,
    ImportChart,
    PagesNotJoinedError,
)
from tramatrack.application.page_stitching import (
    StitchingError,
    crop_blank_margins,
    stitch_pages,
)
from tramatrack.infrastructure.pdf_reader import PdfChartReader

Pixels = npt.NDArray[np.uint8]
OVERLAP = 30
PAGE_MARGIN = 25


def _chart() -> Pixels:
    chart = generate(ChartSpec(rows=40, cols=50, colors=8, seed=5))
    return crop_blank_margins(chart.image)  # type: ignore[return-value]


def _tiles(whole: Pixels, rows: int, cols: int) -> list[Pixels]:
    """Cut the chart in tiles that overlap and put each on a bigger page."""
    height, width = whole.shape[:2]
    tiles = []
    for r in range(rows):
        for c in range(cols):
            top = max(0, r * height // rows - OVERLAP)
            bottom = min(height, (r + 1) * height // rows + OVERLAP)
            left = max(0, c * width // cols - OVERLAP)
            right = min(width, (c + 1) * width // cols + OVERLAP)
            tile = whole[top:bottom, left:right]
            page = np.full(
                (tile.shape[0] + 2 * PAGE_MARGIN + r * 7, tile.shape[1] + 90, 3),
                255,
                np.uint8,
            )
            page[PAGE_MARGIN + r * 7 :][: tile.shape[0], 40:][:, : tile.shape[1]] = tile
            tiles.append(page)
    return tiles


def _same_drawing(joined: Pixels, whole: Pixels) -> bool:
    inner = crop_blank_margins(joined)
    return inner is not None and np.array_equal(inner, crop_blank_margins(whole))


@pytest.mark.parametrize(("rows", "cols"), [(1, 2), (2, 1), (2, 2)])
def test_joins_pages_in_any_layout_and_order(rows: int, cols: int) -> None:
    whole = _chart()
    tiles = _tiles(whole, rows, cols)
    np.random.default_rng(1).shuffle(tiles)

    assert _same_drawing(stitch_pages(tiles), whole)


def test_one_page_is_kept_without_its_margins() -> None:
    whole = _chart()

    assert _same_drawing(stitch_pages(_tiles(whole, 1, 1)), whole)


def test_blank_pages_are_ignored() -> None:
    whole = _chart()
    tiles = [*_tiles(whole, 1, 2), np.full((300, 200, 3), 255, np.uint8)]

    assert _same_drawing(stitch_pages(tiles), whole)


def test_pages_that_do_not_overlap_are_not_joined() -> None:
    first = _tiles(_chart(), 1, 1)[0]
    other = generate(ChartSpec(rows=30, cols=30, colors=6, seed=9)).image

    with pytest.raises(StitchingError):
        stitch_pages([first, other])


def test_only_blank_pages_are_not_joined() -> None:
    with pytest.raises(StitchingError):
        stitch_pages([np.full((50, 50, 3), 255, np.uint8)])


def _save_pdf(pages: list[Pixels], path: Path) -> Path:
    document = pymupdf.open()
    for pixels in pages:
        height, width = pixels.shape[:2]
        page = document.new_page(width=width * 72 / 150, height=height * 72 / 150)
        buffer = io.BytesIO()
        Image.fromarray(pixels).save(buffer, format="PNG")
        page.insert_image(page.rect, stream=buffer.getvalue())
    document.save(path)
    return path


def test_reader_gives_every_page(tmp_path: Path) -> None:
    pages = _tiles(_chart(), 1, 2)
    path = _save_pdf(pages, tmp_path / "a.pdf")

    chart = PdfChartReader().read(path)

    assert chart.page_count == 2
    assert len(chart.pages) == 2
    assert chart.pixels.shape == chart.pages[0].shape


def test_import_joins_the_pages_of_a_pdf(tmp_path: Path) -> None:
    whole = _chart()
    path = _save_pdf(_tiles(whole, 2, 2), tmp_path / "a.pdf")

    chart = ImportChart([PdfChartReader()]).run(path)

    assert _same_drawing(chart.pixels, whole)
    assert chart.pages == ()
    assert chart.page_count == 4


def test_import_offers_the_first_page_when_pages_do_not_join(tmp_path: Path) -> None:
    first = _tiles(_chart(), 1, 1)[0]
    other = generate(ChartSpec(rows=30, cols=30, colors=6, seed=9)).image
    path = _save_pdf([first, other], tmp_path / "a.pdf")
    importer = ImportChart([PdfChartReader()])

    with pytest.raises(PagesNotJoinedError) as error:
        importer.run(path)

    assert isinstance(error.value, ChartFileError)
    assert error.value.first_page.pixels.shape[:2] == (
        error.value.first_page.height,
        error.value.first_page.width,
    )
    assert importer.run(path, first_page_only=True).pages == ()
