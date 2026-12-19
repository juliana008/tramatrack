"""Grid size written in the chart file, offered as a suggestion (RF58)."""

import re
from dataclasses import dataclass

MAX_SIDE = 2000
"""Largest count of columns or rows taken as a real grid size."""
MIN_NUMBERED = 5
"""Fewest border numbers needed to trust the numbering of an edge."""

_SIZE = re.compile(
    r"\b(?:pattern\s+size|chart\s+size|design\s+size|stitch\s+count|size|"
    r"tamanho(?:\s+do\s+(?:gr[aá]fico|padr[aã]o))?|dimens[oõ]es)\s*[:=-]?\s*"
    r"(\d{1,4})\s*(?:w|l|c)?\s*[x×*]\s*(\d{1,4})\s*(?:h|a)?"
    r"(?P<tail>[^\n]{0,12})",
    re.IGNORECASE,
)
_PHYSICAL = re.compile(
    r"^\s*(?:cm|mm|in\b|inch|inches|polegadas?|pol\b|[\"”“″']|ct\b.*(?:aida|cm))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class GridSizeHint:
    """A grid size the file says, or its border numbers imply.

    Attributes:
        cols: Number of columns.
        rows: Number of rows.
        source: The text of the file that states the size.
        from_borders: True when the size comes from the numbers printed along
            the borders instead of a written size.
    """

    cols: int
    rows: int
    source: str = ""
    from_borders: bool = False


def parse_size_text(text: str) -> GridSizeHint | None:
    """Find a size such as "Pattern size: 48 x 57" in the text of a file.

    A size followed by a physical unit (cm, mm, inches, the quote marks) is
    not a count of cells and is ignored.

    Args:
        text: The text of the file.

    Returns:
        The first size that counts cells, or None.
    """
    for found in _SIZE.finditer(text):
        if _PHYSICAL.match(found.group("tail")):
            continue
        cols, rows = int(found.group(1)), int(found.group(2))
        if 1 <= cols <= MAX_SIDE and 1 <= rows <= MAX_SIDE:
            return GridSizeHint(cols, rows, found.group(0).strip())
    return None


def count_from_numbers(numbers: list[int]) -> int | None:
    """Tell how many cells an edge has from the numbers printed along it.

    Only numbering that counts every cell (1, 2, 3...) gives the size. With a
    step (5, 10, 15...) the last number is only a lower bound, so nothing is
    suggested.

    Args:
        numbers: The numbers read along one edge, in any order.

    Returns:
        The count, or None when the numbers do not count every cell.
    """
    distinct = sorted(set(numbers))
    if len(distinct) < MIN_NUMBERED or distinct[0] != 1:
        return None
    if distinct != list(range(1, distinct[-1] + 1)) or distinct[-1] > MAX_SIDE:
        return None
    return distinct[-1]
