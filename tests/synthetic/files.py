"""Write synthetic charts as PNG, JPG and PDF, scanned or vector."""

import io
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf
from PIL import Image

from synthetic.generator import (
    BLACK,
    FABRIC,
    THIN_LINE,
    Rgb,
    Style,
    SyntheticChart,
    grid_corners,
    ink_for,
)

JPEG_QUALITY = 90


def save_image(chart: SyntheticChart, path: Path) -> Path:
    """Save the chart image as PNG or JPG, by the file extension.

    Args:
        chart: The chart.
        path: Where to save, ending in .png, .jpg or .jpeg.

    Returns:
        The path.
    """
    picture = Image.fromarray(chart.image)
    if path.suffix.lower() in {".jpg", ".jpeg"}:
        picture.save(path, format="JPEG", quality=JPEG_QUALITY)
    else:
        picture.save(path, format="PNG")
    return path


def save_scanned_pdf(chart: SyntheticChart, path: Path, dpi: int = 150) -> Path:
    """Save the chart image as a one-page PDF, like a scanner does.

    Args:
        chart: The chart.
        path: Where to save.
        dpi: Resolution the page claims for the image.

    Returns:
        The path.
    """
    height, width = chart.image.shape[:2]
    buffer = io.BytesIO()
    Image.fromarray(chart.image).save(buffer, format="PNG")
    document = pymupdf.open()
    page = document.new_page(width=width * 72 / dpi, height=height * 72 / dpi)
    page.insert_image(page.rect, stream=buffer.getvalue())
    document.save(path)
    document.close()
    return path


def save_vector_pdf(chart: SyntheticChart, path: Path) -> npt.NDArray[np.float64]:
    """Save the clean chart as a vector PDF, like design software exports.

    The distortion is ignored: vector files are never scanned. One pixel of
    the clean chart is one PDF point.

    Args:
        chart: The chart.
        path: Where to save.

    Returns:
        The grid corners on the page, in points, in the order of
        SyntheticChart.corners.
    """
    spec = chart.spec
    cell, margin = spec.cell_px, spec.margin_px
    rows, cols = chart.rows, chart.cols
    document = pymupdf.open()
    page = document.new_page(
        width=cols * cell + 2 * margin, height=rows * cell + 2 * margin
    )
    if spec.style != Style.SYMBOLS:
        for index, thread in enumerate(chart.palette):
            shape = page.new_shape()
            for row, col in np.argwhere(chart.cells == index):
                left, top = margin + col * cell, margin + row * cell
                shape.draw_rect(pymupdf.Rect(left, top, left + cell, top + cell))
            shape.finish(color=None, fill=unit_rgb(thread.rgb), width=0)
            shape.commit()
    if spec.style != Style.COLOR:
        font_size = cell * 0.7
        for row, col in np.argwhere(chart.cells != FABRIC):
            thread = chart.palette[int(chart.cells[row, col])]
            ink = ink_for(thread.rgb) if spec.style == Style.COLOR_SYMBOLS else BLACK
            text_width = pymupdf.get_text_length(
                thread.symbol, fontname="helv", fontsize=font_size
            )
            origin = pymupdf.Point(
                margin + (col + 0.5) * cell - text_width / 2,
                margin + (row + 0.5) * cell + font_size * 0.35,
            )
            page.insert_text(
                origin,
                thread.symbol,
                fontname="helv",
                fontsize=font_size,
                color=unit_rgb(ink),
            )
    draw_vector_lines(page, chart)
    draw_vector_numbers(page, chart)
    document.save(path)
    document.close()
    return grid_corners(spec)


def draw_vector_lines(page: pymupdf.Page, chart: SyntheticChart) -> None:
    """Draw the thin cell lines and the thick lines on a PDF page."""
    spec = chart.spec
    cell, margin = spec.cell_px, spec.margin_px
    rows, cols = chart.rows, chart.cols
    right, bottom = margin + cols * cell, margin + rows * cell
    for col in range(cols + 1):
        bold = col % spec.bold_every == 0 or col == cols
        x = margin + col * cell
        page.draw_line(
            (x, margin),
            (x, bottom),
            color=unit_rgb(BLACK if bold else THIN_LINE),
            width=2 if bold else 0.5,
        )
    for row in range(rows + 1):
        bold = row % spec.bold_every == 0 or row == rows
        y = margin + row * cell
        page.draw_line(
            (margin, y),
            (right, y),
            color=unit_rgb(BLACK if bold else THIN_LINE),
            width=2 if bold else 0.5,
        )


def draw_vector_numbers(page: pymupdf.Page, chart: SyntheticChart) -> None:
    """Write the cell numbers along the top and left margins of a PDF page."""
    spec = chart.spec
    cell, margin = spec.cell_px, spec.margin_px
    font_size = max(8, margin // 4)
    for col in range(spec.bold_every, chart.cols + 1, spec.bold_every):
        text = str(col)
        text_width = pymupdf.get_text_length(text, fontname="helv", fontsize=font_size)
        origin = pymupdf.Point(margin + col * cell - text_width / 2, margin - 6)
        page.insert_text(origin, text, fontname="helv", fontsize=font_size)
    for row in range(spec.bold_every, chart.rows + 1, spec.bold_every):
        text = str(row)
        text_width = pymupdf.get_text_length(text, fontname="helv", fontsize=font_size)
        origin = pymupdf.Point(
            margin - 6 - text_width, margin + row * cell + font_size * 0.35
        )
        page.insert_text(origin, text, fontname="helv", fontsize=font_size)


def unit_rgb(rgb: Rgb) -> tuple[float, float, float]:
    """Convert a 0 to 255 color to the 0 to 1 color PDF drawing expects."""
    red, green, blue = rgb
    return red / 255, green / 255, blue / 255
