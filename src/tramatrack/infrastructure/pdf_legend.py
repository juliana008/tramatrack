"""Read the legend of a text PDF: swatch, thread brand and code (RF13).

A legend line is a line of text that names a brand and a code (for example
"DMC 310") with a small filled square just before it. The square gives the
color the line belongs to. A count of stitches at the end of the line (RF14)
is read too. Lines without a swatch, or whose text names no brand and code,
are left out.
"""

import re
from collections import defaultdict

import pymupdf

from tramatrack.domain.legend import LegendEntry

MAX_SWATCH_PT = 40.0
"""Largest side of a square taken as a swatch, in points."""
MAX_GAP_PT = 40.0
"""Farthest a swatch may lie to the left of the text it belongs to."""
WHITE_LEVEL = 0.98
"""A swatch with all channels at or above this is the paper, not a color."""

_LINE = re.compile(
    r"\b(DMC|Anchor|Madeira|Coats|Cosmo|Olympus)\b\.?\s*[:#-]?\s*"
    r"(B5200|ECRU|BLANC|[A-Z]?\d{1,5})\b",
    re.IGNORECASE,
)
_STITCHES = re.compile(
    r"(\d{1,3}(?:[.,\s]\d{3})+|\d+)\s*(?:pontos?|points?|stitch(?:es)?|pts?|x)?\s*$",
    re.IGNORECASE,
)


def read_legend(page: pymupdf.Page) -> tuple[LegendEntry, ...]:
    """Read the legend lines of a page.

    Args:
        page: A page of a PDF.

    Returns:
        The legend lines, from the top of the page down. Empty if the page
        has no text lines with a swatch.
    """
    swatches = _swatches(page)
    if not swatches:
        return ()
    entries = []
    for top, left, bottom, text in _text_lines(page):
        found = _LINE.search(text)
        if found is None:
            continue
        rgb = _swatch_before(swatches, left, (top + bottom) / 2)
        if rgb is None:
            continue
        brand, code = found.group(1), found.group(2).upper()
        stitches = _stitches(text[found.end() :])
        entries.append(LegendEntry(rgb, _brand_name(brand), code, stitches))
    return tuple(entries)


def _stitches(rest: str) -> int | None:
    """Read the stitch count at the end of what follows the code, if any."""
    found = _STITCHES.search(rest.strip())
    if found is None:
        return None
    return int(re.sub(r"\D", "", found.group(1)))


def _brand_name(brand: str) -> str:
    return brand.upper() if brand.upper() == "DMC" else brand.capitalize()


def _text_lines(page: pymupdf.Page) -> list[tuple[float, float, float, str]]:
    """Return (top, left, bottom, text) of every line of text, top first."""
    words: dict[tuple[int, int], list[tuple[float, float, float, float, str]]]
    words = defaultdict(list)
    for x0, y0, x1, y1, word, block, line, _ in page.get_text("words"):  # type: ignore[no-untyped-call]
        words[block, line].append((x0, y0, x1, y1, word))
    lines = [
        (
            min(w[1] for w in parts),
            min(w[0] for w in parts),
            max(w[3] for w in parts),
            " ".join(w[4] for w in sorted(parts)),
        )
        for parts in words.values()
    ]
    return sorted(lines)


def _swatches(page: pymupdf.Page) -> list[tuple[pymupdf.Rect, tuple[int, int, int]]]:
    """Return the small, roughly square, filled shapes that are not white."""
    found = []
    for drawing in page.get_drawings():
        fill = drawing.get("fill")
        rect = drawing["rect"]
        if fill is None or len(fill) != 3 or min(fill) >= WHITE_LEVEL:
            continue
        width, height = rect.width, rect.height
        if not 0 < width <= MAX_SWATCH_PT or not 0 < height <= MAX_SWATCH_PT:
            continue
        if not 0.5 <= width / height <= 2:
            continue
        found.append(
            (rect, (round(fill[0] * 255), round(fill[1] * 255), round(fill[2] * 255)))
        )
    return found


def _swatch_before(
    swatches: list[tuple[pymupdf.Rect, tuple[int, int, int]]],
    left: float,
    middle: float,
) -> tuple[int, int, int] | None:
    """Return the color of the swatch just left of a text line, if any."""
    best: tuple[float, tuple[int, int, int]] | None = None
    for rect, rgb in swatches:
        gap = left - rect.x1
        if not -1 <= gap <= MAX_GAP_PT or not rect.y0 <= middle <= rect.y1:
            continue
        if best is None or gap < best[0]:
            best = (gap, rgb)
    return None if best is None else best[1]
