"""Read the Anchor Mouliné color chart of a product catalog PDF (RF39).

A product catalog has the color charts of many kinds of thread, all alike: a
grid of small pictures of thread, each with its five-digit code to the right.
The chart itself does not say which thread it shows. The pages of the product,
just before the chart, do.
"""

import re
import unicodedata
from pathlib import Path

import numpy as np
import numpy.typing as npt
import pymupdf

from tramatrack.application.ports import NoColorChartError, UnreadableCatalogError
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import ANCHOR, Thread

PRODUCT = "anchor mouline"
"""Name of the thread in the catalog, in lower case and without accents."""
PAGES_AFTER_NAME = 2
"""How far the chart may come after a page that names the thread."""
MIN_COLORS = 30
"""A page with fewer colors is about something else, such as a thread stand."""
MAX_GAP_PT = 20.0
"""Farthest a code may be from its swatch, in points."""
MAX_SWATCH_PT = 100.0
"""Largest side of a swatch, in points."""
RENDER_DPI = 200
SIDE_MARGIN = 0.15
"""Part of the width left out at each end of a swatch, which is rounded."""
EDGE_MARGIN = 0.25
"""Part of the height left out at the top and at the bottom of a swatch."""

_CODE = re.compile(r"\d{5}")

Box = tuple[float, float, float, float]
"""Left, top, right and bottom, in points."""


class PdfThreadCatalogReader:
    """Implements ThreadCatalogReader for the PDF of a product catalog."""

    def read(self, path: Path) -> list[Thread]:
        """Read the Anchor Mouliné color chart of a catalog.

        Args:
            path: The catalog file.

        Returns:
            The threads of the chart, each code only once.

        Raises:
            UnreadableCatalogError: If the PDF is damaged or protected.
            NoColorChartError: If the PDF has no Anchor Mouliné chart.
        """
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass or not document.is_pdf:
                    msg = f"Cannot open {path.name}"
                    raise UnreadableCatalogError(msg)
                return _read_chart(document, path.name)
        except (RuntimeError, ValueError, OSError) as error:
            msg = f"Cannot read PDF {path.name}"
            raise UnreadableCatalogError(msg) from error


def _read_chart(document: pymupdf.Document, name: str) -> list[Thread]:
    """Read the page with the most colors among the ones near the product."""
    best: dict[str, Box] = {}
    chart: pymupdf.Page | None = None
    for index in _pages_near_product(document):
        page = document[index]
        swatches = _swatches_by_code(page)
        if len(swatches) >= MIN_COLORS and len(swatches) > len(best):
            best, chart = swatches, page
    if chart is None:
        msg = f"No {PRODUCT} color chart in {name}"
        raise NoColorChartError(msg)
    colors = _colors(chart, list(best.values()))
    return [Thread(ANCHOR, code, rgb) for code, rgb in zip(best, colors, strict=True)]


def _pages_near_product(document: pymupdf.Document) -> list[int]:
    """Return the pages that name the thread and the few after each of them."""
    near: set[int] = set()
    for index in range(document.page_count):
        if PRODUCT in _plain(str(document[index].get_text())):
            near.update(range(index, index + PAGES_AFTER_NAME + 1))
    return sorted(index for index in near if index < document.page_count)


def _plain(text: str) -> str:
    """Return a text in lower case, without accents or repeated spaces."""
    letters = unicodedata.normalize("NFKD", text)
    kept = "".join(char for char in letters if not unicodedata.combining(char))
    return " ".join(kept.casefold().split())


def _swatches_by_code(page: pymupdf.Page) -> dict[str, Box]:
    """Return the picture just to the left of each code of a page."""
    pictures: list[Box] = [
        box
        for info in page.get_image_info()
        if 0 < (box := info["bbox"])[2] - box[0] <= MAX_SWATCH_PT
        and 0 < box[3] - box[1] <= MAX_SWATCH_PT
    ]
    found: dict[str, Box] = {}
    for left, top, _right, bottom, word, *_ in page.get_text("words"):
        if not _CODE.fullmatch(word):
            continue
        middle = (top + bottom) / 2
        beside = [
            box
            for box in pictures
            if box[1] <= middle <= box[3] and -1 <= left - box[2] <= MAX_GAP_PT
        ]
        if beside:
            found.setdefault(word, max(beside, key=lambda box: box[2]))
    return found


def _colors(page: pymupdf.Page, swatches: list[Box]) -> list[Rgb]:
    """Return the color of each swatch, as the page shows it."""
    scale = RENDER_DPI / 72
    pixmap = page.get_pixmap(
        matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False
    )
    data = np.frombuffer(pixmap.samples, dtype=np.uint8)
    pixels = data.reshape(pixmap.height, pixmap.width, 3)
    return [_color(pixels, box, scale) for box in swatches]


def _color(pixels: npt.NDArray[np.uint8], box: Box, scale: float) -> Rgb:
    """Return the median color of the middle of a swatch.

    The picture shows the threads, with light and shadow between them, so the
    median is closer to the thread than any single pixel.
    """
    left, top, right, bottom = box
    side, edge = (right - left) * SIDE_MARGIN, (bottom - top) * EDGE_MARGIN
    middle = pixels[
        _span(top + edge, bottom - edge, scale), _span(left + side, right - side, scale)
    ]
    red, green, blue = np.median(middle.reshape(-1, 3), axis=0)
    return round(float(red)), round(float(green)), round(float(blue))


def _span(start: float, end: float, scale: float) -> slice:
    """Return the pixels between two points, at least one."""
    first = int(start * scale)
    return slice(first, max(first + 1, int(end * scale)))
