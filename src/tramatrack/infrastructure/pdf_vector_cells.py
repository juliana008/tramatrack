"""Exact reading of the grid and cell colors of a vector PDF page (RF16).

A chart exported by design software is a drawing: lines for the grid and
filled rectangles for the cells. Reading those drawing commands gives the
grid and the colors as the file has them, with no image analysis.

Finding the grid:

1. Lines. Every straight horizontal or vertical stroke is a candidate grid
   line. Strokes at the same position are joined, so a line drawn in short
   pieces counts as one.
2. Long lines. Lines much shorter than the longest ones belong to a legend,
   a title or the numbers in the margin, and are left out.
3. Even spacing. The grid is the longest run of evenly spaced lines, across
   and down. Every line of the run must cross the whole grid.

Reading the cells:

1. The page starts white, like the paper.
2. Filled rectangles are painted in drawing order, the later over the
   earlier. A rectangle paints only the cells it covers completely, so a
   small square used as a symbol does not change the color of its cell.
3. A page with a picture over the grid is not a pure drawing, so it is not
   read this way.

Half stitches (RF17): a filled triangle whose corners are three corners of one
cell is half a stitch. It does not paint the cell. Its color and cell are
kept apart, so a cell may hold two triangles of different colors.

Printed codes (RF57): the text of a word lying inside a cell is kept with the
cell, so the code can be checked against the legend later.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

import numpy as np
import numpy.typing as npt
import pymupdf

from tramatrack.application.chart_import import CellCode, ExactCells, ExactHalf
from tramatrack.domain.grid import Grid, InvalidGridError

FloatArray = npt.NDArray[np.float64]

SAME_POSITION = 0.1
"""Strokes this close, in points, lie on the same line."""
STRAIGHT = 0.01
"""A stroke whose ends differ by at most this much across is straight."""
LONG_SHARE = 0.5
"""Lines shorter than this share of the longest line are left out."""
SPACING_SLACK = 0.05
"""Share of the cell size the spacing of grid lines may vary by. The outer
frame is often drawn a little inside the last cell, and a bold line drawn
as two thin ones sits between them."""
CLOSE_SHARE = 0.2
"""Lines closer than this share of the usual spacing are one line."""
COVER_SLACK = 0.1
"""Share of the cell size a line or a rectangle may fall short by."""
MIN_CELLS = 2
"""A grid needs at least this many columns and rows."""
THIN_FILL = 2.0
"""A filled rectangle at most this thick, in points, may be a grid line."""
THIN_RATIO = 10.0
"""A thin filled rectangle this many times longer than thick is a line."""
WHITE = 255.0
MIN_CORNERS = 4
"""Distinct corners of a rectangle."""
TRIANGLE = 3
"""Distinct corners of a triangle."""


@dataclass
class _Line:
    """Strokes at one position, across or down the page."""

    position: float
    spans: list[tuple[float, float]]

    @property
    def start(self) -> float:
        return min(low for low, _ in self.spans)

    @property
    def end(self) -> float:
        return max(high for _, high in self.spans)

    @property
    def length(self) -> float:
        """Length covered by the strokes, without counting overlaps twice."""
        total, reach = 0.0, -np.inf
        for low, high in sorted(self.spans):
            if high > reach:
                total += high - max(low, reach)
                reach = high
        return total


def read_exact_cells(page: pymupdf.Page, scale: float) -> ExactCells | None:
    """Read the grid and the cell colors of a vector page.

    Args:
        page: The page, as PyMuPDF opened it.
        scale: Pixels per point of the image the page was drawn into.

    Returns:
        The grid in pixels of the image and the color of each cell, or None
        when the drawing has no clear grid or a picture covers it.
    """
    drawings = page.get_drawings()
    found = _find_lattice(drawings)
    if found is None:
        return None
    xs, ys = found
    area = pymupdf.Rect(xs[0], ys[0], xs[-1], ys[-1])
    if any(pymupdf.Rect(info["bbox"]).intersects(area) for info in _pictures(page)):
        return None
    rgb = _paint_cells(drawings, xs, ys)
    halves = _find_halves(drawings, xs, ys)
    codes = _find_codes(page, xs, ys)
    return _on_image(page, scale, xs, ys, rgb, halves, codes)


def read_vector_grid(page: pymupdf.Page, scale: float) -> Grid | None:
    """Read only the grid of a vector page, even when pictures fill its cells.

    Some programs draw the grid as lines but each stitch as a small picture.
    The lines still give the exact grid; the colors are then read from the
    pixels.

    Args:
        page: The page, as PyMuPDF opened it.
        scale: Pixels per point of the image the page was drawn into.

    Returns:
        The grid in pixels of the image, or None when the drawing has no
        clear grid.
    """
    found = _find_lattice(page.get_drawings())
    if found is None:
        return None
    xs, ys = found
    empty = np.full((len(ys) - 1, len(xs) - 1, 3), WHITE)
    cells = _on_image(page, scale, xs, ys, empty, [], [])
    return None if cells is None else cells.grid


def _pictures(page: pymupdf.Page) -> list[dict[str, Any]]:
    images: list[dict[str, Any]] = page.get_image_info()
    return images


def _find_lattice(
    drawings: list[dict[str, Any]],
) -> tuple[FloatArray, FloatArray] | None:
    """Return the x of the columns' lines and the y of the rows' lines."""
    across, down = _strokes(drawings)
    columns = _even_run(_merge_close(_long_lines(_join(down))))
    rows = _even_run(_merge_close(_long_lines(_join(across))))
    if columns is None or rows is None:
        return None
    xs = np.array([line.position for line in columns])
    ys = np.array([line.position for line in rows])
    slack_x = COVER_SLACK * (xs[1] - xs[0])
    slack_y = COVER_SLACK * (ys[1] - ys[0])
    crosses_down = all(
        line.start <= ys[0] + slack_y and line.end >= ys[-1] - slack_y
        for line in columns
    )
    crosses_across = all(
        line.start <= xs[0] + slack_x and line.end >= xs[-1] - slack_x for line in rows
    )
    if not (crosses_down and crosses_across):
        return None
    return xs, ys


def _strokes(
    drawings: list[dict[str, Any]],
) -> tuple[list[tuple[float, float, float]], list[tuple[float, float, float]]]:
    """Return the straight strokes, as position, start and end.

    Returns:
        The horizontal strokes (y, x0, x1) and the vertical ones (x, y0, y1).
    """
    across: list[tuple[float, float, float]] = []
    down: list[tuple[float, float, float]] = []
    for drawing in drawings:
        if drawing.get("color") is None:
            _add_thin_fills(drawing, across, down)
            continue
        for start, end in _segments(drawing["items"]):
            if abs(start.y - end.y) <= STRAIGHT and abs(start.x - end.x) > STRAIGHT:
                low, high = sorted((start.x, end.x))
                across.append(((start.y + end.y) / 2, low, high))
            elif abs(start.x - end.x) <= STRAIGHT and abs(start.y - end.y) > STRAIGHT:
                low, high = sorted((start.y, end.y))
                down.append(((start.x + end.x) / 2, low, high))
    return across, down


def _add_thin_fills(
    drawing: dict[str, Any],
    across: list[tuple[float, float, float]],
    down: list[tuple[float, float, float]],
) -> None:
    """Add the thin filled rectangles of a drawing as lines.

    Some design programs draw each grid line as a long, thin filled
    rectangle instead of a stroke. Its middle is where the line is.
    """
    if drawing.get("fill") is None:
        return
    for item in drawing["items"]:
        if item[0] != "re":
            continue
        rect = pymupdf.Rect(item[1])
        if 0 < rect.height <= THIN_FILL and rect.width >= THIN_RATIO * rect.height:
            across.append(((rect.y0 + rect.y1) / 2, rect.x0, rect.x1))
        elif 0 < rect.width <= THIN_FILL and rect.height >= THIN_RATIO * rect.width:
            down.append(((rect.x0 + rect.x1) / 2, rect.y0, rect.y1))


def _segments(
    items: Iterable[tuple[Any, ...]],
) -> Iterator[tuple[pymupdf.Point, pymupdf.Point]]:
    """Yield the straight pieces of a path: its lines and rectangle sides."""
    for item in items:
        kind = item[0]
        if kind == "l":
            yield item[1], item[2]
        elif kind in {"re", "qu"}:
            quad = item[1].quad if kind == "re" else item[1]
            corners = (quad.ul, quad.ur, quad.lr, quad.ll)
            for index, corner in enumerate(corners):
                yield corner, corners[(index + 1) % 4]


def _join(strokes: list[tuple[float, float, float]]) -> list[_Line]:
    """Join the strokes that lie on the same line."""
    lines: list[_Line] = []
    for position, low, high in sorted(strokes):
        if lines and position - lines[-1].position <= SAME_POSITION:
            lines[-1].spans.append((low, high))
        else:
            lines.append(_Line(position, [(low, high)]))
    return lines


def _long_lines(lines: list[_Line]) -> list[_Line]:
    if not lines:
        return []
    longest = max(line.length for line in lines)
    return [line for line in lines if line.length >= LONG_SHARE * longest]


def _merge_close(lines: list[_Line]) -> list[_Line]:
    """Merge lines much closer together than a cell into one line.

    A bold line is sometimes drawn as two thin lines a fraction of a point
    apart. Each group counts as one line, in the middle of the group.
    """
    if len(lines) < MIN_CELLS + 1:
        return lines
    gaps = np.diff([line.position for line in lines])
    reach = CLOSE_SHARE * float(np.median(gaps))
    merged: list[list[_Line]] = [[lines[0]]]
    for line in lines[1:]:
        if line.position - merged[-1][-1].position <= reach:
            merged[-1].append(line)
        else:
            merged.append([line])
    return [
        _Line(
            float(np.mean([line.position for line in group])),
            [span for line in group for span in line.spans],
        )
        for group in merged
    ]


def _even_run(lines: list[_Line]) -> list[_Line] | None:
    """Return the longest run of evenly spaced lines, or None if too short.

    Each gap is compared with the usual gap between the lines, so one gap a
    little off (a frame drawn inside the last cell, a bold line) does not
    break the run.
    """
    if len(lines) < MIN_CELLS + 1:
        return None
    gaps = np.diff([line.position for line in lines])
    spacing = float(np.median(gaps))
    even = np.abs(gaps - spacing) <= SPACING_SLACK * spacing
    best: tuple[int, int] = (0, 0)
    start = 0
    for index in range(len(gaps) + 1):
        if index == len(gaps) or not even[index]:
            if index - start > best[1] - best[0]:
                best = (start, index)
            start = index + 1
    first, last = best
    if last - first < MIN_CELLS:
        return None
    return lines[first : last + 1]


def _paint_cells(
    drawings: list[dict[str, Any]], xs: FloatArray, ys: FloatArray
) -> FloatArray:
    """Paint the filled rectangles over white cells, in drawing order."""
    rgb = np.full((len(ys) - 1, len(xs) - 1, 3), WHITE)
    slack_x = COVER_SLACK * (xs[1] - xs[0])
    slack_y = COVER_SLACK * (ys[1] - ys[0])
    for drawing in drawings:
        fill = drawing.get("fill")
        if fill is None:
            continue
        color = np.array(_to_rgb(fill)) * WHITE
        opacity = drawing.get("fill_opacity")
        alpha = 1.0 if opacity is None else float(opacity)
        for rect in _filled_rects(drawing["items"]):
            first_col = int(np.searchsorted(xs, rect.x0 - slack_x))
            last_col = int(np.searchsorted(xs, rect.x1 + slack_x, side="right")) - 1
            first_row = int(np.searchsorted(ys, rect.y0 - slack_y))
            last_row = int(np.searchsorted(ys, rect.y1 + slack_y, side="right")) - 1
            if last_col <= first_col or last_row <= first_row:
                continue
            cells = rgb[first_row:last_row, first_col:last_col]
            cells[...] = cells * (1.0 - alpha) + color * alpha
    return rgb


def _filled_rects(items: list[tuple[Any, ...]]) -> list[pymupdf.Rect]:
    """Return the rectangles of a filled path, or none if it has other shapes."""
    if items and all(item[0] == "re" for item in items):
        return [pymupdf.Rect(item[1]) for item in items]
    if items and all(item[0] == "qu" and item[1].is_rectangular for item in items):
        quads = [item[1] for item in items]
        if all(_axis_aligned(quad) for quad in quads):
            return [quad.rect for quad in quads]
        return []
    if items and all(item[0] == "l" for item in items):
        points = [point for item in items for point in item[1:]]
        if len(_distinct(points)) < MIN_CORNERS:
            return []  # a triangle is half a cell, not a rectangle
        box = pymupdf.Rect(points[0], points[0])
        for point in points[1:]:
            box |= point
        on_corners = all(
            min(abs(point.x - box.x0), abs(point.x - box.x1)) <= STRAIGHT
            and min(abs(point.y - box.y0), abs(point.y - box.y1)) <= STRAIGHT
            for point in points
        )
        return [box] if on_corners and not box.is_empty else []
    return []


def _distinct(points: list[pymupdf.Point]) -> set[tuple[float, float]]:
    return {(round(point.x, 2), round(point.y, 2)) for point in points}


def _find_halves(
    drawings: list[dict[str, Any]], xs: FloatArray, ys: FloatArray
) -> list[tuple[int, int, tuple[int, int, int]]]:
    """Find the filled triangles that make up half of a cell.

    Returns:
        The row, the column and the color, from 0 to 255, of each one, in
        the order the page draws them.
    """
    slack_x = COVER_SLACK * (xs[1] - xs[0])
    slack_y = COVER_SLACK * (ys[1] - ys[0])
    halves = []
    for drawing in drawings:
        fill = drawing.get("fill")
        items = drawing["items"]
        if fill is None or not items or any(item[0] != "l" for item in items):
            continue
        points = [point for item in items for point in item[1:]]
        if len(_distinct(points)) != TRIANGLE:
            continue
        box = pymupdf.Rect(points[0], points[0])
        for point in points[1:]:
            box |= point
        col = int(np.searchsorted(xs, (box.x0 + box.x1) / 2)) - 1
        row = int(np.searchsorted(ys, (box.y0 + box.y1) / 2)) - 1
        if not (0 <= col < len(xs) - 1 and 0 <= row < len(ys) - 1):
            continue
        fits = (
            abs(box.x0 - xs[col]) <= slack_x
            and abs(box.x1 - xs[col + 1]) <= slack_x
            and abs(box.y0 - ys[row]) <= slack_y
            and abs(box.y1 - ys[row + 1]) <= slack_y
        )
        on_corners = all(
            min(abs(point.x - box.x0), abs(point.x - box.x1)) <= STRAIGHT
            and min(abs(point.y - box.y0), abs(point.y - box.y1)) <= STRAIGHT
            for point in points
        )
        if fits and on_corners:
            red, green, blue = (round(v * WHITE) for v in _to_rgb(fill))
            halves.append((row, col, (red, green, blue)))
    return halves


def _find_codes(
    page: pymupdf.Page, xs: FloatArray, ys: FloatArray
) -> list[tuple[int, int, str]]:
    """Find the text printed inside each cell of the grid.

    Returns:
        The row, the column and the upper-case text of each cell with text.
    """
    words: dict[tuple[int, int], list[tuple[float, float, str]]] = {}
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        col = int(np.searchsorted(xs, (x0 + x1) / 2)) - 1
        row = int(np.searchsorted(ys, (y0 + y1) / 2)) - 1
        if 0 <= col < len(xs) - 1 and 0 <= row < len(ys) - 1:
            words.setdefault((row, col), []).append((y0, x0, str(word)))
    return [
        (row, col, " ".join(word for _, _, word in sorted(parts)).upper())
        for (row, col), parts in sorted(words.items())
    ]


def _axis_aligned(quad: pymupdf.Quad) -> bool:
    return abs(quad.ul.y - quad.ur.y) <= STRAIGHT and abs(quad.ul.x - quad.ll.x) <= (
        STRAIGHT
    )


def _to_rgb(color: tuple[float, ...]) -> tuple[float, float, float]:
    """Convert a gray, RGB or CMYK drawing color, from 0 to 1, to RGB."""
    if len(color) == 1:
        return color[0], color[0], color[0]
    if len(color) == 4:
        cyan, magenta, yellow, black = color
        return (
            (1 - cyan) * (1 - black),
            (1 - magenta) * (1 - black),
            (1 - yellow) * (1 - black),
        )
    red, green, blue = color[:3]
    return red, green, blue


def _on_image(
    page: pymupdf.Page,
    scale: float,
    xs: FloatArray,
    ys: FloatArray,
    rgb: FloatArray,
    halves: list[tuple[int, int, tuple[int, int, int]]],
    codes: list[tuple[int, int, str]],
) -> ExactCells | None:
    """Place the grid on the drawn image, turned like the page is shown."""
    matrix = page.rotation_matrix * pymupdf.Matrix(scale, scale)
    points = [
        pymupdf.Point(x, y) * matrix
        for x, y in ((xs[0], ys[0]), (xs[-1], ys[0]), (xs[-1], ys[-1]), (xs[0], ys[-1]))
    ]
    corners = [(float(point.x), float(point.y)) for point in points]
    turns = -(page.rotation // 90) % 4
    turned = np.rot90(rgb, k=turns)
    # Where each cell of the page lands once the page is turned.
    places = np.rot90(
        np.arange(rgb.shape[0] * rgb.shape[1]).reshape(rgb.shape[:2]), k=turns
    )
    rows, cols = int(turned.shape[0]), int(turned.shape[1])
    try:
        grid = Grid(
            cols,
            rows,
            min(corners, key=lambda p: p[0] + p[1]),
            max(corners, key=lambda p: p[0] - p[1]),
            max(corners, key=lambda p: p[0] + p[1]),
            max(corners, key=lambda p: p[1] - p[0]),
        )
    except InvalidGridError:
        return None
    pixels = np.clip(np.rint(turned), 0, 255).astype(np.uint8)
    turned_halves = []
    for row, col, color in halves:
        new_row, new_col = np.argwhere(places == row * rgb.shape[1] + col)[0]
        turned_halves.append(ExactHalf(int(new_row), int(new_col), color))
    turned_codes = []
    for row, col, text in codes:
        new_row, new_col = np.argwhere(places == row * rgb.shape[1] + col)[0]
        turned_codes.append(CellCode(int(new_row), int(new_col), text))
    return ExactCells(
        grid,
        np.ascontiguousarray(pixels),
        tuple(turned_halves),
        tuple(turned_codes),
    )
