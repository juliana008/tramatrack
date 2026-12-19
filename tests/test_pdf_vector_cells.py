from collections.abc import Callable
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf
import pytest

from synthetic.files import draw_vector_lines, save_vector_pdf, unit_rgb
from synthetic.generator import WHITE, ChartSpec, Style, SyntheticChart, generate
from tramatrack.application.chart_import import ChartImage, ExactCells
from tramatrack.infrastructure.pdf_reader import RENDER_DPI, PdfChartReader

SCALE = RENDER_DPI / 72


def _truth(chart: SyntheticChart) -> npt.NDArray[np.uint8]:
    colors = np.array([WHITE, *(thread.rgb for thread in chart.palette)])
    return colors[chart.cells + 1].astype(np.uint8)


def _read(path: Path) -> tuple[ChartImage, ExactCells]:
    image = PdfChartReader().read(path)
    assert image.exact is not None
    return image, image.exact


def _center_pixels(image: ChartImage, exact: ExactCells) -> npt.NDArray[np.uint8]:
    grid = exact.grid
    pixels = np.zeros((grid.rows, grid.cols, 3), dtype=np.uint8)
    for row in range(grid.rows):
        for col in range(grid.cols):
            x, y = grid.cell_center(row, col)
            pixels[row, col] = image.pixels[int(y), int(x)]
    return pixels


@pytest.mark.parametrize("style", [Style.COLOR, Style.COLOR_SYMBOLS])
def test_reads_the_grid_and_every_cell_color(tmp_path: Path, style: Style) -> None:
    chart = generate(ChartSpec(rows=25, cols=30, colors=8, style=style, seed=3))
    points = save_vector_pdf(chart, tmp_path / "grafico.pdf")

    _, exact = _read(tmp_path / "grafico.pdf")

    assert (exact.grid.cols, exact.grid.rows) == (30, 25)
    assert np.allclose(np.array(exact.grid.corners), points * SCALE)
    assert np.array_equal(exact.rgb, _truth(chart))


def test_close_colors_stay_apart(tmp_path: Path) -> None:
    chart = generate(ChartSpec(colors=8, close_colors=True, seed=11))
    save_vector_pdf(chart, tmp_path / "grafico.pdf")

    _, exact = _read(tmp_path / "grafico.pdf")

    assert np.array_equal(exact.rgb, _truth(chart))


def test_a_chart_of_symbols_only_has_white_cells(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=12, cols=15, style=Style.SYMBOLS, seed=4))
    save_vector_pdf(chart, tmp_path / "grafico.pdf")

    _, exact = _read(tmp_path / "grafico.pdf")

    assert (exact.grid.cols, exact.grid.rows) == (15, 12)
    assert np.all(exact.rgb == 255)


def test_the_grid_lies_on_the_drawn_image(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=20, cols=24, seed=5))
    save_vector_pdf(chart, tmp_path / "grafico.pdf")

    image, exact = _read(tmp_path / "grafico.pdf")

    assert np.array_equal(_center_pixels(image, exact), exact.rgb)


@pytest.mark.parametrize("rotation", [90, 180, 270])
def test_a_turned_page_gives_the_grid_as_shown(tmp_path: Path, rotation: int) -> None:
    chart = generate(ChartSpec(rows=12, cols=18, seed=6))
    save_vector_pdf(chart, tmp_path / "grafico.pdf")
    with pymupdf.open(tmp_path / "grafico.pdf") as document:
        document[0].set_rotation(rotation)
        document.save(tmp_path / "virado.pdf")

    image, exact = _read(tmp_path / "virado.pdf")

    expected = (12, 18) if rotation == 180 else (18, 12)
    assert (exact.grid.rows, exact.grid.cols) == expected
    assert np.array_equal(_center_pixels(image, exact), exact.rgb)


def _page_with_lines(
    path: Path,
    draw: Callable[[pymupdf.Page], None],
    rows: int = 4,
    cols: int = 5,
    cell: float = 20.0,
) -> Path:
    document = pymupdf.open()
    page = document.new_page(width=300, height=300)
    draw(page)
    for col in range(cols + 1):
        x = 40 + col * cell
        page.draw_line((x, 40), (x, 40 + rows * cell), color=(0, 0, 0), width=0.5)
    for row in range(rows + 1):
        y = 40 + row * cell
        page.draw_line((40, y), (40 + cols * cell, y), color=(0, 0, 0), width=0.5)
    document.save(path)
    document.close()
    return path


def test_lines_drawn_in_pieces_count_as_one(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page(width=200, height=200)
    shape = page.new_shape()
    for row in range(4):
        for col in range(5):
            left, top = 20 + col * 10, 20 + row * 10
            shape.draw_rect(pymupdf.Rect(left, top, left + 10, top + 10))
    shape.finish(color=(0, 0, 0), width=0.3)
    shape.commit()
    document.save(tmp_path / "pedacos.pdf")
    document.close()

    _, exact = _read(tmp_path / "pedacos.pdf")

    assert (exact.grid.cols, exact.grid.rows) == (5, 4)


def test_a_small_square_symbol_keeps_the_cell_color(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        page.draw_rect(pymupdf.Rect(40, 40, 60, 60), color=None, fill=(1, 0, 0))
        page.draw_rect(pymupdf.Rect(45, 45, 55, 55), color=None, fill=(0, 0, 0))

    _, exact = _read(_page_with_lines(tmp_path / "simbolo.pdf", draw))

    assert tuple(exact.rgb[0, 0]) == (255, 0, 0)
    assert tuple(exact.rgb[0, 1]) == (255, 255, 255)


def test_a_rectangle_over_many_cells_paints_them_all(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        page.draw_rect(pymupdf.Rect(0, 0, 300, 300), color=None, fill=(1, 1, 0.8))
        page.draw_rect(pymupdf.Rect(60, 60, 100, 100), color=None, fill=(0, 0, 1))

    _, exact = _read(_page_with_lines(tmp_path / "bloco.pdf", draw))

    blue = np.zeros((4, 5), dtype=bool)
    blue[1:3, 1:3] = True
    assert np.all(exact.rgb[blue] == (0, 0, 255))
    assert np.all(exact.rgb[~blue] == (255, 255, 204))


def test_a_see_through_fill_is_blended(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        page.draw_rect(
            pymupdf.Rect(40, 40, 60, 60), color=None, fill=(0, 0, 0), fill_opacity=0.5
        )

    _, exact = _read(_page_with_lines(tmp_path / "transparente.pdf", draw))

    assert tuple(exact.rgb[0, 0]) == (128, 128, 128)


def test_a_legend_below_the_grid_is_left_out(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        for index in range(3):
            top = 160 + index * 15
            page.draw_rect(
                pymupdf.Rect(45, top, 55, top + 10), color=(0, 0, 0), fill=(0, 1, 0)
            )
            page.draw_line((60, top + 12), (90, top + 12), color=(0, 0, 0))

    _, exact = _read(_page_with_lines(tmp_path / "legenda.pdf", draw))

    assert (exact.grid.cols, exact.grid.rows) == (5, 4)
    assert exact.grid.top_left == pytest.approx((40 * SCALE, 40 * SCALE))


def test_a_page_without_a_grid_is_not_read_exactly(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Gráfico de ponto cruz")
    page.draw_line((72, 80), (300, 80), color=(0, 0, 0))
    page.draw_rect(pymupdf.Rect(72, 100, 200, 160), color=(0, 0, 0))
    document.save(tmp_path / "texto.pdf")
    document.close()

    assert PdfChartReader().read(tmp_path / "texto.pdf").exact is None


def test_a_picture_over_the_grid_is_not_read_exactly(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=10, cols=12, seed=7))
    points = save_vector_pdf(chart, tmp_path / "grafico.pdf")
    with pymupdf.open(tmp_path / "grafico.pdf") as document:
        page = document[0]
        picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), False)
        picture.clear_with(200)
        left, top = points[0]
        page.insert_image(pymupdf.Rect(left, top, left + 30, top + 30), pixmap=picture)
        document.save(tmp_path / "com_foto.pdf")

    assert PdfChartReader().read(tmp_path / "com_foto.pdf").exact is None


def test_uneven_lines_are_not_a_grid(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page(width=300, height=300)
    for x in (20, 40, 75, 90, 140):
        page.draw_line((x, 20), (x, 200), color=(0, 0, 0))
    for y in (20, 40, 60, 80):
        page.draw_line((20, y), (140, y), color=(0, 0, 0))
    document.save(tmp_path / "torto.pdf")
    document.close()

    assert PdfChartReader().read(tmp_path / "torto.pdf").exact is None


def test_cells_left_blank_are_white(tmp_path: Path) -> None:
    chart = generate(ChartSpec(rows=10, cols=10, fabric_share=0.5, seed=8))
    document = pymupdf.open()
    page = document.new_page(width=260, height=260)
    draw_vector_lines(page, chart)
    page.draw_rect(
        pymupdf.Rect(48, 48, 64, 64), color=None, fill=unit_rgb(chart.palette[0].rgb)
    )
    document.save(tmp_path / "vazio.pdf")
    document.close()

    _, exact = _read(tmp_path / "vazio.pdf")

    assert tuple(exact.rgb[0, 0]) == chart.palette[0].rgb
    assert np.all(exact.rgb.reshape(-1, 3)[1:] == 255)


def _triangle(page: pymupdf.Page, corners: list[tuple[float, float]], fill) -> None:  # type: ignore[no-untyped-def]
    page.draw_polyline([*corners, corners[0]], color=None, fill=fill, closePath=True)


def test_a_filled_triangle_is_a_half_stitch_not_a_painted_cell(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        _triangle(page, [(60, 40), (80, 40), (80, 60)], (1, 0, 0))

    _, exact = _read(_page_with_lines(tmp_path / "meio.pdf", draw))

    assert [(h.row, h.col, h.rgb) for h in exact.halves] == [(0, 1, (255, 0, 0))]
    assert tuple(exact.rgb[0, 1]) == (255, 255, 255)


def test_two_triangles_of_two_colors_in_a_cell_are_two_half_stitches(
    tmp_path: Path,
) -> None:
    def draw(page: pymupdf.Page) -> None:
        _triangle(page, [(60, 60), (80, 60), (60, 80)], (1, 0, 0))
        _triangle(page, [(80, 60), (80, 80), (60, 80)], (0, 0, 1))

    _, exact = _read(_page_with_lines(tmp_path / "dois.pdf", draw))

    assert sorted((h.row, h.col, h.rgb) for h in exact.halves) == [
        (1, 1, (0, 0, 255)),
        (1, 1, (255, 0, 0)),
    ]


def test_a_triangle_that_is_not_half_a_cell_is_ignored(tmp_path: Path) -> None:
    def draw(page: pymupdf.Page) -> None:
        _triangle(page, [(45, 45), (55, 45), (50, 55)], (0, 0, 0))

    _, exact = _read(_page_with_lines(tmp_path / "pequeno.pdf", draw))

    assert exact.halves == ()


def test_a_turned_page_turns_the_half_stitches_with_the_cells(
    tmp_path: Path,
) -> None:
    def draw(page: pymupdf.Page) -> None:
        _triangle(page, [(100, 40), (120, 40), (120, 60)], (1, 0, 0))

    path = _page_with_lines(tmp_path / "meio.pdf", draw)
    with pymupdf.open(path) as document:
        document[0].set_rotation(90)
        document.save(tmp_path / "virado.pdf")

    _, exact = _read(tmp_path / "virado.pdf")

    # Row 0, column 3 turns clockwise into row 3, last column.
    assert [(h.row, h.col) for h in exact.halves] == [(3, 3)]


def _page_with_codes(path: Path, rotation: int = 0) -> Path:
    def draw(page: pymupdf.Page) -> None:
        page.insert_text((43, 55), "310", fontname="helv", fontsize=7)
        page.insert_text((83, 75), "a", fontname="helv", fontsize=7)
        page.insert_text((200, 250), "999", fontname="helv", fontsize=7)

    _page_with_lines(path, draw)
    if rotation:
        with pymupdf.open(path) as document:
            document[0].set_rotation(rotation)
            document.save(path.with_name("virado.pdf"))
        return path.with_name("virado.pdf")
    return path


def test_the_text_inside_a_cell_is_kept_with_the_cell(tmp_path: Path) -> None:
    _, exact = _read(_page_with_codes(tmp_path / "codigos.pdf"))

    found = {(code.row, code.col): code.text for code in exact.codes}

    assert found == {(0, 0): "310", (1, 2): "A"}


def test_a_turned_page_gives_the_codes_in_the_turned_cells(tmp_path: Path) -> None:
    _, exact = _read(_page_with_codes(tmp_path / "codigos.pdf", rotation=180))

    found = {(code.row, code.col): code.text for code in exact.codes}

    assert found == {(3, 4): "310", (2, 2): "A"}
