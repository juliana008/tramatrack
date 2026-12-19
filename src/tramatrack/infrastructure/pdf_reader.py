"""ChartReader for PDF files, scanned or vector."""

from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf

from tramatrack.application.chart_import import (
    ChartImage,
    ChartKind,
    UnreadableFileError,
)

RENDER_DPI = 200
MAX_SIDE_PX = 8000
POINTS_PER_INCH = 72


class PdfChartReader:
    """Read the first page of a PDF with PyMuPDF.

    A scanned page (only a picture) gives the picture at its own resolution.
    A vector page is drawn at 200 dpi, smaller if the page is huge.
    """

    def can_read(self, path: Path) -> bool:
        """Say whether the extension is .pdf."""
        return path.suffix.lower() == ".pdf"

    def read(self, path: Path) -> ChartImage:
        """Read a PDF chart.

        Args:
            path: The file.

        Returns:
            The chart as RGB pixels.

        Raises:
            UnreadableFileError: If the PDF is damaged, protected or empty.
        """
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass or document.page_count < 1:
                    msg = f"Cannot open {path.name}"
                    raise UnreadableFileError(msg)
                page = document[0]
                scanned = _scanned_picture(document, page)
                if scanned is not None:
                    pixmap, dpi = scanned
                    kind = ChartKind.SCANNED_PDF
                else:
                    pixmap, dpi = _render(page), float(RENDER_DPI)
                    kind = ChartKind.VECTOR_PDF
                pixels = _to_rgb(pixmap)
                return ChartImage(pixels, kind, document.page_count, dpi)
        except UnreadableFileError:
            raise
        except (RuntimeError, ValueError, OSError) as error:
            msg = f"Cannot read PDF {path.name}"
            raise UnreadableFileError(msg) from error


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


def _render(page: pymupdf.Page) -> pymupdf.Pixmap:
    rect = page.rect
    scale = RENDER_DPI / POINTS_PER_INCH
    longest = max(rect.width, rect.height) * scale
    if longest > MAX_SIDE_PX:
        scale *= MAX_SIDE_PX / longest
    return page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)


def _to_rgb(pixmap: pymupdf.Pixmap) -> npt.NDArray[np.uint8]:
    if pixmap.colorspace is None or pixmap.colorspace.n != 3 or pixmap.alpha:
        pixmap = pymupdf.Pixmap(pymupdf.csRGB, pixmap, 0)
    data = np.frombuffer(pixmap.samples, dtype=np.uint8)
    return data.reshape(pixmap.height, pixmap.width, 3).copy()
