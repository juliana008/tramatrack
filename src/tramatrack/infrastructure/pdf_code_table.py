"""Read a thread catalog of any brand from a PDF table (RF39).

The table has the columns "Código", "Nome" and "Cor", in any order and side by
side as many times as fit in the page. The color is written as #RRGGBB or, in
its place, painted in the cell. The file does not say the brand.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median

import pymupdf

from tramatrack.application.ports import (
    UNKNOWN_BRAND,
    NoColorChartError,
    UnreadableCatalogError,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import Thread, ThreadKey, thread_key
from tramatrack.infrastructure.pdf_thread_table import hex_color, plain_text

CODE, NAME, COLOR = "code", "name", "color"
SAME_LINE_PT = 2.0
"""How far apart the middles of words of the same line may be, in points."""
CELL_GAP = 0.6
"""Smallest gap between two cells of a line, in heights of the text."""
MAX_ROW_REACH_PT = 20.0
"""Farthest a line of a cell may be from the middle of its row, in points."""
ROW_REACH = 0.75
"""The same, as a part of the usual distance between rows."""
MIN_SWATCH_PT = 4.0
"""Smallest height of a painted color, so that ruled lines are not taken."""

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True)
class _Cell:
    """A piece of text of one line, in points."""

    left: float
    right: float
    middle: float
    text: str


@dataclass(frozen=True)
class _Column:
    """A heading: what the column has and which of the tables it is of."""

    cell: _Cell
    kind: str
    table: int


class PdfCodeTableReader:
    """Implements ThreadCatalogReader for a PDF table of code, name and color."""

    def read(self, path: Path) -> list[Thread]:
        """Read every color of the tables.

        A line without a color, such as a title, is left out.

        Args:
            path: The catalog file.

        Returns:
            The threads, each code only once, with UNKNOWN_BRAND.

        Raises:
            UnreadableCatalogError: If the PDF is damaged or protected.
            NoColorChartError: If the PDF has no such table.
        """
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass or not document.is_pdf:
                    msg = f"Cannot open {path.name}"
                    raise UnreadableCatalogError(msg)
                threads = _read_document(document)
        except (RuntimeError, ValueError, OSError) as error:
            msg = f"Cannot read PDF {path.name}"
            raise UnreadableCatalogError(msg) from error
        if not threads:
            msg = f"No table of codes and colors in {path.name}"
            raise NoColorChartError(msg)
        return threads


def _read_document(document: pymupdf.Document) -> list[Thread]:
    threads: dict[ThreadKey, Thread] = {}
    columns: list[_Column] = []
    for number in range(document.page_count):
        page = document[number]
        cells: list[_Cell] = []
        # A page may go on with the table without repeating the headings.
        for line in _lines(page):
            headings = _headings(line)
            if not headings:
                cells += line
                continue
            _add_rows(page, columns, cells, threads)
            columns, cells = headings, []
        _add_rows(page, columns, cells, threads)
    return list(threads.values())


def _lines(page: pymupdf.Page) -> list[list[_Cell]]:
    """Return the cells of each line of a page, from the top down."""
    lines: list[list[tuple[float, float, float, float, str]]] = []
    words = [
        ((top + bottom) / 2, left, right, bottom - top, word)
        for left, top, right, bottom, word, *_ in page.get_text("words")
    ]
    for word in sorted(words):
        if lines and word[0] - lines[-1][0][0] <= SAME_LINE_PT:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [_cells(line) for line in lines]


def _cells(line: Sequence[tuple[float, float, float, float, str]]) -> list[_Cell]:
    """Join the words of a line that have only a space between them."""
    cells: list[_Cell] = []
    for middle, left, right, height, word in sorted(line, key=lambda item: item[1]):
        if cells and left - cells[-1].right <= CELL_GAP * height:
            last = cells[-1]
            cells[-1] = _Cell(last.left, right, last.middle, f"{last.text} {word}")
        else:
            cells.append(_Cell(left, right, middle, word))
    return cells


def _headings(line: Sequence[_Cell]) -> list[_Column]:
    """Return the columns of a line of headings, or nothing for another line."""
    columns: list[_Column] = []
    table = -1
    for cell in line:
        text = plain_text(cell.text)
        kind = ""
        if re.fullmatch(r"codigos?|cod\.?", text):
            kind, table = CODE, table + 1
        elif text.startswith("nome"):
            kind = NAME
        elif re.fullmatch(r"cor|cores|hex|cor \(?(hex|#rrggbb)\)?", text):
            kind = COLOR
        columns.append(_Column(cell, kind, max(table, 0)))
    kinds = {column.kind for column in columns}
    return columns if {CODE, COLOR} <= kinds else []


def _column_of(cell: _Cell, columns: Sequence[_Column]) -> _Column:
    """Return the heading a cell is aligned with: left, middle or right."""

    def distance(column: _Column) -> float:
        left = abs(cell.left - column.cell.left)
        right = abs(cell.right - column.cell.right)
        center = abs(cell.left + cell.right - column.cell.left - column.cell.right) / 2
        return min(left, right, center)

    return min(columns, key=distance)


def _add_rows(
    page: pymupdf.Page,
    columns: Sequence[_Column],
    cells: Sequence[_Cell],
    threads: dict[ThreadKey, Thread],
) -> None:
    """Add the threads of the cells under some headings."""
    if not columns:
        return
    placed = [(_column_of(cell, columns), cell) for cell in cells]
    drawings: list[dict[str, object]] | None = None
    for table in sorted({column.table for column in columns}):
        inside = [item for item in placed if item[0].table == table]
        codes = [cell for column, cell in inside if column.kind == CODE]
        others = [item for item in inside if item[0].kind != CODE]
        gaps = [b.middle - a.middle for a, b in zip(codes, codes[1:], strict=False)]
        reach = MAX_ROW_REACH_PT
        if gaps:
            reach = min(reach, ROW_REACH * median(gaps))
        rows: list[list[tuple[_Column, _Cell]]] = [[] for _ in codes]
        for column, cell in others:
            near = min(
                range(len(codes)),
                key=lambda i: abs(codes[i].middle - cell.middle),
                default=None,
            )
            if near is not None and abs(codes[near].middle - cell.middle) <= reach:
                rows[near].append((column, cell))
        own = [column for column in columns if column.table == table]
        painted = [column.cell for column in own if column.kind == COLOR]
        # The last name is the Portuguese one, when there are two.
        names = [column for column in own if column.kind == NAME][-1:]
        for code, row in zip(codes, rows, strict=True):
            rgb = hex_color(" ".join(cell.text for _, cell in row))
            if rgb is None and painted:
                if drawings is None:
                    drawings = page.get_drawings()
                rgb = _painted(drawings, painted, code)
            if rgb is None:
                continue
            words = " ".join(cell.text for column, cell in row if column in names)
            name = " ".join(_HEX.sub("", words).split())
            thread = Thread(UNKNOWN_BRAND, code.text, rgb, color_name=name)
            threads.setdefault(thread_key(thread.brand, thread.code), thread)


def _painted(
    drawings: Sequence[dict[str, object]], headings: Sequence[_Cell], code: _Cell
) -> Rgb | None:
    """Return the smallest box painted under a color heading, beside a code."""
    boxes = []
    for drawing in drawings:
        fill, rect = drawing.get("fill"), drawing["rect"]
        assert isinstance(rect, pymupdf.Rect)
        if (
            isinstance(fill, tuple)
            and len(fill) == 3
            and rect.height >= MIN_SWATCH_PT
            and rect.y0 <= code.middle <= rect.y1
            # The background of a row or of the page is not a color of a cell.
            and not (rect.x0 < code.right and rect.x1 > code.left)
            and any(rect.x0 < cell.right and rect.x1 > cell.left for cell in headings)
        ):
            boxes.append((rect.width * rect.height, fill))
    if not boxes:
        return None
    red, green, blue = min(boxes)[1]
    return round(red * 255), round(green * 255), round(blue * 255)
