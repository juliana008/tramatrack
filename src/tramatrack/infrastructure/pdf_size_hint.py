"""Read the grid size a text PDF states, or numbers along its borders (RF58)."""

from collections import defaultdict
from collections.abc import Iterable

import pymupdf

from tramatrack.domain.grid_size_hint import (
    GridSizeHint,
    count_from_numbers,
    parse_size_text,
)

ALIGN_PT = 3.0
"""How far numbers of one border may stray from a common line, in points."""


def read_size_hint(document: pymupdf.Document) -> GridSizeHint | None:
    """Find the grid size a PDF states.

    The written size ("Pattern size: 48 x 57") comes first. Without it, the
    numbers printed along the top and the left borders give the columns and
    rows, when they count every cell.

    Args:
        document: The PDF.

    Returns:
        The size, or None when the file says none.
    """
    for page in (document[i] for i in range(document.page_count)):
        hint = parse_size_text(page.get_text())
        if hint is not None:
            return hint
    return _from_borders(document[0]) if document.page_count else None


def _from_borders(page: pymupdf.Page) -> GridSizeHint | None:
    """Read the size from rows and columns of numbers counting 1, 2, 3..."""
    across: dict[int, list[int]] = defaultdict(list)
    down: dict[int, list[int]] = defaultdict(list)
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        if not word.isdigit():
            continue
        across[round((y0 + y1) / 2 / ALIGN_PT)].append(int(word))
        down[round((x0 + x1) / 2 / ALIGN_PT)].append(int(word))
    cols = _best_count(across.values())
    rows = _best_count(down.values())
    if cols is None or rows is None:
        return None
    return GridSizeHint(cols, rows, "numbers along the borders")


def _best_count(lines: Iterable[list[int]]) -> int | None:
    counts = [
        count for numbers in lines if (count := count_from_numbers(numbers)) is not None
    ]
    return max(counts) if counts else None
