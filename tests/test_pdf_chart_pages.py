"""Vector PDFs as some design programs export them, and their extra pages."""

from pathlib import Path

import numpy as np
import pymupdf

from tramatrack.application.chart_import import ImportChart
from tramatrack.application.grid_detection import DetectGrid
from tramatrack.infrastructure.opencv_grid_detector import OpenCvGridDetector
from tramatrack.infrastructure.pdf_reader import PdfChartReader

LEFT, TOP, CELL = 40.0, 40.0, 9.0
COLS, ROWS = 23, 17


def _thin_line(page: pymupdf.Page, rect: pymupdf.Rect, gray: float = 0.5) -> None:
    page.draw_rect(rect, color=None, fill=(gray, gray, gray), width=0)


def _draw_grid(page: pymupdf.Page, *, double_bold: bool = False) -> None:
    """Grid lines as thin filled rectangles, a stroked frame slightly inside."""
    right, bottom = LEFT + COLS * CELL, TOP + ROWS * CELL
    for col in range(1, COLS):
        x = LEFT + col * CELL
        _thin_line(page, pymupdf.Rect(x - 0.25, TOP, x + 0.25, bottom))
        if double_bold and col % 10 == 0:
            _thin_line(page, pymupdf.Rect(x - 0.7, TOP, x - 0.3, bottom), 0.0)
    for row in range(1, ROWS):
        y = TOP + row * CELL
        _thin_line(page, pymupdf.Rect(LEFT, y - 0.25, right, y + 0.25))
        if double_bold and row % 10 == 0:
            _thin_line(page, pymupdf.Rect(LEFT, y - 0.7, right, y - 0.3), 0.0)
    page.draw_rect(
        pymupdf.Rect(LEFT + 0.25, TOP + 0.25, right - 0.25, bottom - 0.25),
        color=(0, 0, 0),
        width=0.5,
    )


def _paint_cells(page: pymupdf.Page) -> None:
    for row in range(0, ROWS, 2):
        for col in range(0, COLS, 3):
            x, y = LEFT + col * CELL, TOP + row * CELL
            page.draw_rect(
                pymupdf.Rect(x, y, x + CELL, y + CELL),
                color=None,
                fill=(0.8, 0.2, 0.3),
                width=0,
            )


def _save(path: Path, *pages: str, double_bold: bool = False) -> Path:
    document = pymupdf.open()
    for kind in pages:
        page = document.new_page(width=595, height=842)
        if kind == "cover":
            page.insert_text((60, 100), "Gráfico de teste", fontsize=24)
            page.draw_rect(pymupdf.Rect(60, 200, 300, 400), color=(0, 0, 0))
        elif kind == "key":
            page.insert_text((60, 100), "Cor  Linha  Nome", fontsize=12)
            for index in range(4):
                y = 120 + index * 20
                page.draw_rect(pymupdf.Rect(60, y, 72, y + 12), fill=(0.2, 0.3, 0.4))
        elif kind == "chart":
            _paint_cells(page)
            _draw_grid(page, double_bold=double_bold)
        elif kind == "pictures":
            picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 4, 4), False)
            picture.clear_with(90)
            for col in range(0, COLS, 4):
                x = LEFT + col * CELL
                page.insert_image(
                    pymupdf.Rect(x, TOP, x + CELL, TOP + CELL), pixmap=picture
                )
            _draw_grid(page)
    document.save(path)
    document.close()
    return path


def test_lines_drawn_as_thin_filled_rectangles_are_a_grid(tmp_path: Path) -> None:
    chart = PdfChartReader().read(_save(tmp_path / "a.pdf", "chart"))

    assert chart.exact is not None
    assert (chart.exact.grid.cols, chart.exact.grid.rows) == (COLS, ROWS)
    assert tuple(chart.exact.rgb[0, 0]) == (204, 51, 77)
    assert tuple(chart.exact.rgb[1, 0]) == (255, 255, 255)


def test_a_bold_line_drawn_as_two_lines_is_one_line(tmp_path: Path) -> None:
    chart = PdfChartReader().read(_save(tmp_path / "a.pdf", "chart", double_bold=True))

    assert chart.exact is not None
    assert (chart.exact.grid.cols, chart.exact.grid.rows) == (COLS, ROWS)


def test_cells_drawn_as_pictures_still_give_the_exact_grid(tmp_path: Path) -> None:
    chart = PdfChartReader().read(_save(tmp_path / "a.pdf", "pictures"))

    assert chart.exact is None
    assert chart.vector_grid is not None
    detection = DetectGrid(OpenCvGridDetector()).run(chart)
    assert (detection.grid.cols, detection.grid.rows) == (COLS, ROWS)
    assert detection.confidence == 1.0
    x, y = detection.grid.top_left
    scale = chart.width / 595
    assert np.allclose((x, y), (LEFT * scale, TOP * scale), atol=1.0)


def test_cover_and_key_pages_are_left_out(tmp_path: Path) -> None:
    path = _save(tmp_path / "a.pdf", "cover", "chart", "key")

    chart = ImportChart([PdfChartReader()]).run(path)

    assert chart.page_count == 3
    assert chart.pages == ()
    assert chart.exact is not None
    assert (chart.exact.grid.cols, chart.exact.grid.rows) == (COLS, ROWS)


def test_only_the_chart_pages_are_joined(tmp_path: Path) -> None:
    path = _save(tmp_path / "a.pdf", "cover", "chart", "chart", "key")

    chart = PdfChartReader().read(path)

    assert len(chart.pages) == 2
