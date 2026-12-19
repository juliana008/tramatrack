"""ChartReader for PDF files, scanned or vector."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf

from tramatrack.application.chart_import import (
    ChartImage,
    ChartKind,
    UnreadableFileError,
)
from tramatrack.infrastructure.pdf_legend import read_legend
from tramatrack.infrastructure.pdf_size_hint import read_size_hint
from tramatrack.infrastructure.pdf_vector_cells import read_exact_cells

RENDER_DPI = 200
MAX_SIDE_PX = 8000
POINTS_PER_INCH = 72


class PdfChartReader:
    """Read the pages of a PDF with PyMuPDF.

    A scanned page (only a picture) gives the picture at its own resolution.
    A vector page is drawn at 200 dpi, smaller if the page is huge, and its
    grid and cell colors of the first page are also read from the drawing
    itself (RF16).
    """

    def can_read(self, path: Path) -> bool:
        """Say whether the extension is .pdf."""
        return path.suffix.lower() == ".pdf"

    def read(self, path: Path) -> ChartImage:
        """Read a PDF chart.

        Args:
            path: The file.

        Returns:
            The first page as RGB pixels and, when there are several pages,
            the pixels of all of them in ``pages``.

        Raises:
            UnreadableFileError: If the PDF is damaged, protected or empty.
        """
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass or document.page_count < 1:
                    msg = f"Cannot open {path.name}"
                    raise UnreadableFileError(msg)
                first = _read_page(document, 0, exact=True)
                legend = tuple(
                    entry for page in document for entry in read_legend(page)
                )
                first = replace(
                    first, legend=legend, size_hint=read_size_hint(document)
                )
                if document.page_count == 1:
                    return first
                pages = (
                    first.pixels,
                    *(
                        _read_page(document, index, exact=False).pixels
                        for index in range(1, document.page_count)
                    ),
                )
                return replace(first, page_count=document.page_count, pages=pages)
        except UnreadableFileError:
            raise
        except (RuntimeError, ValueError, OSError) as error:
            msg = f"Cannot read PDF {path.name}"
            raise UnreadableFileError(msg) from error


def _read_page(document: pymupdf.Document, index: int, *, exact: bool) -> ChartImage:
    """Read one page as a chart."""
    page = document[index]
    scanned = _scanned_picture(document, page)
    if scanned is not None:
        pixmap, dpi = scanned
        return ChartImage(
            _to_rgb(pixmap), ChartKind.SCANNED_PDF, document.page_count, dpi
        )
    scale = _render_scale(page)
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
    return ChartImage(
        _to_rgb(pixmap),
        ChartKind.VECTOR_PDF,
        document.page_count,
        float(RENDER_DPI),
        read_exact_cells(page, scale) if exact else None,
    )


def _scanned_picture(
    document: pymupdf.Document, page: pymupdf.Page
) -> tuple[pymupdf.Pixmap, float] | None:
    """Return the picture of a page that is only a picture, with its dpi."""
    images = page.get_images(full=True)
    if len(images) != 1 or page.get_text().strip() or page.get_drawings():
        return None
    xref = images[0][0]
    pixmap = pymupdf.Pixmap(document, xref)
    rect = page.rect
    if rect.width <= 0 or pixmap.width < 1:
        return None
    dpi = pixmap.width / rect.width * POINTS_PER_INCH
    return pixmap, dpi


def _render_scale(page: pymupdf.Page) -> float:
    """Return the pixels per point to draw a vector page at."""
    rect = page.rect
    scale = RENDER_DPI / POINTS_PER_INCH
    longest = max(rect.width, rect.height) * scale
    if longest > MAX_SIDE_PX:
        scale *= MAX_SIDE_PX / longest
    return scale


def _to_rgb(pixmap: pymupdf.Pixmap) -> npt.NDArray[np.uint8]:
    if pixmap.colorspace is None or pixmap.colorspace.n != 3 or pixmap.alpha:
        pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap, 0)
    data = np.frombuffer(pixmap.samples, dtype=np.uint8)
    return data.reshape(pixmap.height, pixmap.width, 3).copy()
