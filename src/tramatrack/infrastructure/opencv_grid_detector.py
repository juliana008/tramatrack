"""GridDetector that finds the grid lines with OpenCV and NumPy (RF06).

The detector works in five steps:

1. Line evidence. Every pixel gets a score for lying on a thin horizontal
   line and another for a thin vertical line: it must be darker (or, with
   less weight, lighter) than the pixels a little before and after it, on
   both sides. An edge between two color blocks scores nothing.
2. Skew. The strongest scores are projected at a range of angles; the angle
   with the sharpest projections is the tilt of the page, which is undone.
3. Cell size. Lines repeat every cell, so the autocorrelation of the
   projections peaks at the cell size, and at multiples of it where there
   are bold lines. Each peak is a candidate, smallest first.
4. Lines. Strokes shorter than a cell (symbols, digits) are removed, and the
   longest chain of evenly spaced peaks is followed in each direction. End
   lines that do not cross the whole grid, such as numbers in the margins,
   are dropped. A straight line fitted to the peaks gives the exact cell
   size and the outer lines of the grid.
5. Confidence. Evenly spaced lines, nothing between them, few lines missing
   and square cells give a confidence near 1. Bold lines every ten cells
   are never handed on as the grid: when the cells between them cannot be
   told apart, there is no grid.
"""

import math
from dataclasses import dataclass

import cv2
import numpy as np
import numpy.typing as npt

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.grid_detection import GridDetection, GridNotFoundError
from tramatrack.domain.grid import Grid, Point

FloatArray = npt.NDArray[np.float64]
Evidence = npt.NDArray[np.float32]

MAX_SIDE_PX = 3000
"""Larger charts are shrunk to this size first, to keep detection quick."""
MIN_CELL_PX = 5.0
"""Smaller cells are not looked for: their colors could not be read anyway."""
MIN_CELLS = 2
"""A grid has at least this many cells in each direction."""

BLUR_SIGMA = 0.8
RIDGE_STEPS = (2, 3)
RIDGE_FULL = 40.0
"""Line contrast, in levels of 0 to 255, that counts as a sure line pixel."""
BRIGHT_WEIGHT = 0.5
"""Light lines count less: the middle of a small cell, between two blurred
dark lines, looks like a light line too."""

MAX_SKEW_DEG = 10.0
COARSE_STEP_DEG = 0.25
FINE_SPAN_DEG = 0.4
FINE_STEP_DEG = 0.02
SURE_LINE = 0.5
ANGLE_SAMPLE = 400_000

PERIOD_CANDIDATES = 4
DIVISOR_SHARE = 0.8
"""A peak that divides a tall one evenly is a candidate if it is this tall."""
MULTIPLE_FROM = 2
MULTIPLE_TOLERANCE = 0.04

LINE_SHARE = 0.15
"""A peak counts as a line when it reaches this share of the strong lines."""
MAX_GAP = 3
"""Faint lines skipped in a row when the line after them is there."""
SEARCH_SHARE = 0.25
START_PEAKS = 12

TRIM_ROUNDS = 3
TRIM_SHARE = 0.5
SPAN_LEVEL = 0.3
STRAGGLER_GAP = 2
STRAGGLER_LINES = 2
STRAGGLER_SHARE = 0.85

ACCEPT_SCORE = 0.5
OVERRUN_CELLS = 2.0
OVERRUN_START = 0.5
OVERRUN_SHARE = 0.5
SPACING_TOLERANCE = 0.15
EVEN_SHARE = 0.5
SQUARE_TOLERANCE = 0.15

EDGE_SLACK = 0.5
"""Pixels a grown cell may stick out of the image."""
INK_MARGIN = 0.25
"""Share of a cell left out on each side when reading its color."""
INK_LEVEL = 40.0
"""Difference from the paper, in levels of 0 to 255, of a colored cell."""
INK_CELLS = 2
"""Colored cells a band needs for the grid to grow over it."""
MAX_EXTEND = 3
"""Most cells the grid grows by on each side past the last line seen."""
PLAIN_SPREAD = 20.0
"""Spread of levels, 0 to 255, inside a cell filled with one color."""


@dataclass(frozen=True)
class _Chain:
    """Lines found one cell apart along one axis of the straightened image.

    Attributes:
        positions: Position of each line, in pixels. Lines skipped as too
            faint sit where the lines around them put them.
        found: Whether each line was seen, or only filled in.
        profile: The projection the lines were found in.
        period: The cell size the lines were looked for with.
    """

    positions: FloatArray
    found: npt.NDArray[np.bool_]
    profile: FloatArray
    period: float

    def __len__(self) -> int:
        return len(self.positions)

    def cut(self, start: int, end: int) -> "_Chain":
        """Keep the lines from start to end, both included."""
        keep = slice(start, end + 1)
        return _Chain(self.positions[keep], self.found[keep], self.profile, self.period)


@dataclass(frozen=True)
class _Axis:
    """Evenly spaced lines along one axis, with how well they fit a grid."""

    first: float
    step: float
    count: int
    quality: float

    @property
    def last(self) -> float:
        return self.first + self.step * (self.count - 1)


class OpenCvGridDetector:
    """Find the grid of a chart from its lines, even on a crooked scan."""

    def detect(self, chart: ChartImage) -> GridDetection:
        """Find the grid of a chart.

        Args:
            chart: The chart as pixels.

        Returns:
            The grid found and the confidence in it.

        Raises:
            GridNotFoundError: If there are no evenly spaced lines.
        """
        pixels, scale = _shrink(chart.pixels)
        across, down = _line_evidence(pixels)
        angle = _skew(across, down)
        rotation, size = _straighten(angle, across.shape[1], across.shape[0])
        rows, cols, confidence = _find_lines(
            _warp(across, rotation, size),
            _warp(down, rotation, size),
            _warp_pixels(pixels, rotation, size),
            _warp_inside(pixels.shape[:2], rotation, size),
        )
        back = cv2.invertAffineTransform(rotation)

        def to_image(x: float, y: float) -> Point:
            image_x = back[0, 0] * x + back[0, 1] * y + back[0, 2]
            image_y = back[1, 0] * x + back[1, 1] * y + back[1, 2]
            return float(image_x) / scale, float(image_y) / scale

        grid = Grid(
            cols=cols.count - 1,
            rows=rows.count - 1,
            top_left=to_image(cols.first, rows.first),
            top_right=to_image(cols.last, rows.first),
            bottom_right=to_image(cols.last, rows.last),
            bottom_left=to_image(cols.first, rows.last),
        )
        return GridDetection(grid, confidence)


def _shrink(pixels: npt.NDArray[np.uint8]) -> tuple[npt.NDArray[np.uint8], float]:
    """Shrink a huge chart, returning the pixels and the scale used."""
    height, width = pixels.shape[:2]
    longest = max(height, width)
    if longest <= MAX_SIDE_PX:
        return pixels, 1.0
    scale = MAX_SIDE_PX / longest
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    shrunk = cv2.resize(pixels, size, interpolation=cv2.INTER_AREA)
    return np.asarray(shrunk, dtype=np.uint8), scale


def _line_evidence(pixels: npt.NDArray[np.uint8]) -> tuple[Evidence, Evidence]:
    """Score each pixel for lying on a thin horizontal or vertical line.

    Each color channel is scored on its own, so a gray line on a colored
    cell of the same brightness is still seen.

    Returns:
        Scores from 0 to 1 for horizontal lines and for vertical lines.
    """
    height, width = pixels.shape[:2]
    across = np.zeros((height, width), dtype=np.float32)
    down = np.zeros((height, width), dtype=np.float32)
    for channel in range(pixels.shape[2]):
        plane = np.asarray(
            cv2.GaussianBlur(
                pixels[:, :, channel].astype(np.float32), (0, 0), BLUR_SIGMA
            ),
            dtype=np.float32,
        )
        for step in RIDGE_STEPS:
            np.maximum(across, _ridge(plane, step, axis=0), out=across)
            np.maximum(down, _ridge(plane, step, axis=1), out=down)
    np.clip(across / RIDGE_FULL, 0.0, 1.0, out=across)
    np.clip(down / RIDGE_FULL, 0.0, 1.0, out=down)
    return across, down


def _ridge(plane: Evidence, step: int, axis: int) -> Evidence:
    """Contrast of each pixel against both neighbors step pixels away."""
    pad = [(0, 0), (0, 0)]
    pad[axis] = (step, step)
    padded = np.pad(plane, pad, mode="edge")
    length = plane.shape[axis]
    before = np.take(padded, range(0, length), axis=axis)
    after = np.take(padded, range(2 * step, length + 2 * step), axis=axis)
    darker = np.minimum(before - plane, after - plane)
    lighter = np.minimum(plane - before, plane - after)
    ridge = np.maximum(np.maximum(darker, BRIGHT_WEIGHT * lighter), 0.0)
    return np.asarray(ridge, dtype=np.float32)


def _skew(across: Evidence, down: Evidence) -> float:
    """Return the tilt of the grid lines, in radians.

    The sure line pixels are projected at each angle; the angle with the
    sharpest projections wins, first roughly and then finely.

    Raises:
        GridNotFoundError: If there are no line pixels at all.
    """
    width = across.shape[1]
    pick_across = _strongest(across)
    pick_down = _strongest(down)
    if len(pick_across) == 0 or len(pick_down) == 0:
        msg = "No lines on the chart"
        raise GridNotFoundError(msg)
    ay, ax = np.divmod(pick_across, width)
    dy, dx = np.divmod(pick_down, width)
    aw = across.ravel()[pick_across]
    dw = down.ravel()[pick_down]

    def sharpness(degrees: float) -> float:
        angle = math.radians(degrees)
        cos, sin = math.cos(angle), math.sin(angle)
        rows = _projection(-ax * sin + ay * cos, aw)
        cols = _projection(dx * cos + dy * sin, dw)
        return _peakiness(rows) + _peakiness(cols)

    coarse = np.arange(
        -MAX_SKEW_DEG, MAX_SKEW_DEG + COARSE_STEP_DEG / 2, COARSE_STEP_DEG
    )
    best = float(coarse[int(np.argmax([sharpness(float(a)) for a in coarse]))])
    fine = np.arange(
        best - FINE_SPAN_DEG, best + FINE_SPAN_DEG + FINE_STEP_DEG / 2, FINE_STEP_DEG
    )
    scores = np.array([sharpness(float(a)) for a in fine])
    index = int(np.argmax(scores))
    degrees = float(fine[index])
    if 0 < index < len(fine) - 1:
        degrees += _vertex(scores[index - 1 : index + 2]) * FINE_STEP_DEG
    return math.radians(degrees)


def _strongest(weights: Evidence) -> npt.NDArray[np.intp]:
    """Flat indices of the sure line pixels, at most ANGLE_SAMPLE of them."""
    candidates = np.flatnonzero(weights >= SURE_LINE)
    if len(candidates) > ANGLE_SAMPLE:
        stride = math.ceil(len(candidates) / ANGLE_SAMPLE)
        candidates = candidates[::stride]
    return candidates


def _projection(positions: npt.NDArray[np.generic], weights: Evidence) -> FloatArray:
    """Sum the weights in one-pixel bins along a rotated axis."""
    values = np.asarray(positions, dtype=np.float64)
    bins = np.rint(values - math.floor(float(values.min()))).astype(np.int64)
    return np.bincount(bins, weights=weights.astype(np.float64))


def _peakiness(profile: FloatArray) -> float:
    total = float(profile.sum())
    if total <= 0:
        return 0.0
    return float(np.square(profile).sum()) / (total * total)


def _vertex(three: FloatArray) -> float:
    """Offset, from -0.5 to 0.5, of the top of a parabola through 3 points."""
    left, middle, right = (float(value) for value in three)
    bend = left - 2 * middle + right
    if bend >= 0:
        return 0.0
    return max(-0.5, min(0.5, 0.5 * (left - right) / bend))


def _straighten(
    angle: float, width: int, height: int
) -> tuple[FloatArray, tuple[int, int]]:
    """Return the affine map that undoes the tilt, and the size it needs."""
    cos, sin = math.cos(angle), math.sin(angle)
    matrix = np.array([[cos, sin, 0.0], [-sin, cos, 0.0]])
    corners = np.array(
        [[0, 0, 1], [width, 0, 1], [width, height, 1], [0, height, 1]],
        dtype=np.float64,
    )
    moved = corners @ matrix.T
    matrix[:, 2] = -moved.min(axis=0)
    span = moved.max(axis=0) - moved.min(axis=0)
    return matrix, (math.ceil(span[0]) + 1, math.ceil(span[1]) + 1)


def _warp(evidence: Evidence, matrix: FloatArray, size: tuple[int, int]) -> Evidence:
    warped = cv2.warpAffine(
        evidence, matrix, size, flags=cv2.INTER_LINEAR, borderValue=0.0
    )
    return np.asarray(warped, dtype=np.float32)


def _warp_pixels(
    pixels: npt.NDArray[np.uint8], matrix: FloatArray, size: tuple[int, int]
) -> npt.NDArray[np.uint8]:
    """Straighten the chart itself, filling the corners with its paper color."""
    paper = tuple(float(value) for value in _paper_color(pixels))
    warped = cv2.warpAffine(
        pixels, matrix, size, flags=cv2.INTER_LINEAR, borderValue=paper
    )
    return np.asarray(warped, dtype=np.uint8)


def _warp_inside(
    shape: tuple[int, ...], matrix: FloatArray, size: tuple[int, int]
) -> npt.NDArray[np.bool_]:
    """Tell which pixels of the straightened image come from the chart."""
    ones = np.ones(shape[:2], dtype=np.uint8)
    warped = cv2.warpAffine(ones, matrix, size, flags=cv2.INTER_NEAREST, borderValue=0)
    return np.asarray(warped, dtype=np.uint8) > 0


def _paper_color(pixels: npt.NDArray[np.uint8]) -> npt.NDArray[np.float64]:
    """Return the color of the background: the median of the image border."""
    border = np.concatenate(
        [pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]], axis=0
    ).astype(np.float64)
    return np.asarray(np.median(border, axis=0), dtype=np.float64)


def _find_lines(
    across: Evidence,
    down: Evidence,
    pixels: npt.NDArray[np.uint8],
    inside: npt.NDArray[np.bool_],
) -> tuple[_Axis, _Axis, float]:
    """Find the horizontal and vertical lines of the straightened evidence.

    Cells are square, so both directions share the candidate cell sizes.
    The smallest candidate that gives a consistent grid wins.

    Args:
        across: Horizontal line scores of the straightened image.
        down: Vertical line scores of the straightened image.
        pixels: The straightened chart, to find cells drawn past the last
            line that was seen.
        inside: Which pixels of the straightened image lie on the chart.

    Returns:
        The horizontal lines (rows), the vertical lines (columns) and the
        confidence in them.

    Raises:
        GridNotFoundError: If no candidate gives lines in both directions.
    """
    best: tuple[float, _Axis, _Axis] | None = None
    periods = sorted(
        _periods(
            across.sum(axis=1, dtype=np.float64), down.sum(axis=0, dtype=np.float64)
        )
    )
    for period in periods:
        row_chain = _chain(across, 1, period)
        col_chain = _chain(down, 0, period)
        if row_chain is None or col_chain is None:
            continue
        row_chain, col_chain = _trim(row_chain, col_chain, across, down)
        rows, cols = _summarize(row_chain), _summarize(col_chain)
        if rows is None or cols is None:
            continue
        rows, cols = _extend_to_ink(rows, cols, pixels, inside)
        if _multiple(rows.step, periods) or _multiple(cols.step, periods):
            # Bold lines every few cells: the cells are smaller than this, but
            # could not be told apart. Better no grid than a wrong one.
            continue
        score = min(
            _confidence(rows, cols),
            _completeness(rows, col_chain, down, along=0),
            _completeness(cols, row_chain, across, along=1),
        )
        if score >= ACCEPT_SCORE:
            return rows, cols, score
        if best is None or score > best[0]:
            best = score, rows, cols
    if best is None:
        msg = "No evenly spaced grid lines found"
        raise GridNotFoundError(msg)
    return best[1], best[2], best[0]


def _extend_to_ink(
    rows: _Axis,
    cols: _Axis,
    pixels: npt.NDArray[np.uint8],
    inside: npt.NDArray[np.bool_],
) -> tuple[_Axis, _Axis]:
    """Grow the grid by whole cells on each side that ends in colored cells.

    Charts drawn as separate colored squares on plain paper have lines only
    between two cells. The outer edge of the drawing is the border of a cell
    against the paper, not a line, and a row with only a few cells may show
    no line either, so the lines found can stop short of the drawing. A side
    grows while the band of cells past it lies on the chart and has plain
    colored cells clearly unlike the paper just beyond them. Comparing with
    the paper nearby keeps uneven lighting from looking like cells, and
    asking for plain cells keeps margin numbers and watermarks out.
    """
    paper = _paper_color(pixels)
    for _ in range(MAX_EXTEND):
        step_r, step_c = rows.step, cols.step
        top = _on_chart(
            inside, (rows.first - step_r, rows.first), (cols.first, cols.last)
        ) and _ink_band(pixels, paper, rows.first - step_r, -step_r, cols, across=True)
        bottom = _on_chart(
            inside, (rows.last, rows.last + step_r), (cols.first, cols.last)
        ) and _ink_band(pixels, paper, rows.last, step_r, cols, across=True)
        left = _on_chart(
            inside, (rows.first, rows.last), (cols.first - step_c, cols.first)
        ) and _ink_band(pixels, paper, cols.first - step_c, -step_c, rows, across=False)
        right = _on_chart(
            inside, (rows.first, rows.last), (cols.last, cols.last + step_c)
        ) and _ink_band(pixels, paper, cols.last, step_c, rows, across=False)
        if not (top or bottom or left or right):
            break
        rows = _Axis(
            rows.first - step_r * top, step_r, rows.count + top + bottom, rows.quality
        )
        cols = _Axis(
            cols.first - step_c * left, step_c, cols.count + left + right, cols.quality
        )
    return rows, cols


def _on_chart(
    inside: npt.NDArray[np.bool_],
    ys: tuple[float, float],
    xs: tuple[float, float],
) -> bool:
    """Tell whether the four corners of a box lie on the chart image."""
    height, width = inside.shape
    for y in ys:
        for x in xs:
            if not (
                -EDGE_SLACK <= y <= height - 1 + EDGE_SLACK
                and -EDGE_SLACK <= x <= width - 1 + EDGE_SLACK
            ):
                return False
            row = min(max(round(y), 0), height - 1)
            col = min(max(round(x), 0), width - 1)
            if not inside[row, col]:
                return False
    return True


def _ink_band(
    pixels: npt.NDArray[np.uint8],
    paper: npt.NDArray[np.float64],
    start: float,
    outward: float,
    other: _Axis,
    *,
    across: bool,
) -> bool:
    """Tell whether a band of cells has enough cells unlike the paper past it.

    Args:
        pixels: The straightened chart.
        paper: Background color, used where the image ends past the band.
        start: Where the band starts, in pixels, along its own axis.
        outward: One cell size, negative when the band grows toward 0.
        other: The lines of the other direction, which split the band into
            cells.
        across: True for a band of one row, False for one column.
    """
    size = abs(outward)
    beyond = start + outward if outward < 0 else start + size
    count = 0
    for index in range(other.count - 1):
        cell_start = other.first + other.step * index
        color = _cell_color(pixels, start, cell_start, size, other.step, across)
        if color is None:
            continue
        near = _cell_color(pixels, beyond, cell_start, size, other.step, across)
        background = paper if near is None else near
        if float(np.max(np.abs(color - background))) >= INK_LEVEL and _plain(
            pixels, start, cell_start, size, other.step, across
        ):
            count += 1
            if count >= INK_CELLS:
                return True
    return False


def _cell_color(
    pixels: npt.NDArray[np.uint8],
    start: float,
    cell_start: float,
    size: float,
    cell_size: float,
    across: bool,
) -> npt.NDArray[np.float64] | None:
    """Median color of the middle of a cell, or None when it is off the image."""
    height, width = pixels.shape[:2]
    a, b = round(start + size * INK_MARGIN), round(start + size * (1 - INK_MARGIN))
    c = round(cell_start + cell_size * INK_MARGIN)
    d = round(cell_start + cell_size * (1 - INK_MARGIN))
    limit_a, limit_c = (height, width) if across else (width, height)
    if a < 0 or c < 0 or b > limit_a or d > limit_c or a >= b or c >= d:
        return None
    patch = (pixels[a:b, c:d] if across else pixels[c:d, a:b]).reshape(-1, 3)
    return np.asarray(np.median(patch, axis=0), dtype=np.float64)


def _plain(
    pixels: npt.NDArray[np.uint8],
    start: float,
    cell_start: float,
    size: float,
    cell_size: float,
    across: bool,
) -> bool:
    """Tell whether the middle of a cell is one flat color, not text."""
    a, b = round(start + size * INK_MARGIN), round(start + size * (1 - INK_MARGIN))
    c = round(cell_start + cell_size * INK_MARGIN)
    d = round(cell_start + cell_size * (1 - INK_MARGIN))
    patch = (pixels[a:b, c:d] if across else pixels[c:d, a:b]).reshape(-1, 3)
    return float(np.max(patch.astype(np.float64).std(axis=0))) <= PLAIN_SPREAD


def _periods(*profiles: FloatArray) -> list[float]:
    """Return candidate cell sizes, from the autocorrelation of projections.

    Args:
        profiles: Projections of line scores, one per direction.

    Returns:
        The lags of the tallest autocorrelation peaks, tallest first, then
        those of the peaks that divide them evenly.
    """
    high = min(len(profile) for profile in profiles) // MIN_CELLS
    low = math.ceil(MIN_CELL_PX)
    if high <= low + 2:
        return []
    correlation = np.zeros(high)
    for profile in profiles:
        correlation += _autocorrelation(profile)[:high]
    window = correlation[low:high]
    is_peak = (window[1:-1] > window[:-2]) & (window[1:-1] >= window[2:])
    peaks = np.flatnonzero(is_peak & (window[1:-1] > 0)) + low + 1
    exact = {
        int(lag): float(lag + _vertex(correlation[lag - 1 : lag + 2])) for lag in peaks
    }
    tallest = peaks[np.argsort(correlation[peaks])[::-1]][:PERIOD_CANDIDATES]
    # With sharp lines, the peaks at a few cells can be a little taller than
    # the one at a single cell, so peaks that divide a tall one evenly are
    # candidates too.
    divisors = [
        int(lag)
        for lag in peaks
        if lag not in tallest
        and any(
            correlation[lag] >= DIVISOR_SHARE * correlation[tall]
            and _multiple(exact[int(tall)], [exact[int(lag)]])
            for tall in tallest
        )
    ]
    return [exact[int(lag)] for lag in [*tallest, *divisors]]


def _autocorrelation(profile: FloatArray) -> FloatArray:
    """Autocorrelation of a projection, 1 at lag 0 (all zeros if flat)."""
    signal = profile.astype(np.float64) - profile.mean()
    size = 1 << (2 * len(signal) - 1).bit_length()
    spectrum = np.fft.rfft(signal, size)
    correlation = np.fft.irfft(spectrum * np.conj(spectrum), size)[: len(signal)]
    if correlation[0] <= 0:
        return np.zeros(len(signal))
    return np.asarray(correlation / correlation[0], dtype=np.float64)


def _chain(evidence: Evidence, along: int, period: float) -> _Chain | None:
    """Follow the evenly spaced lines about one period apart.

    Args:
        evidence: Line scores of the straightened image, for one direction.
        along: 1 for horizontal lines (summed along x), 0 for vertical ones.
        period: Expected distance between lines, in pixels.

    Returns:
        The lines, or None when there are not enough of them.
    """
    # Symbol strokes and digits are shorter than a cell; grid lines are not.
    length = max(3, round(period))
    shape = (length, 1) if along == 1 else (1, length)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, shape)
    opened = cv2.morphologyEx(evidence, cv2.MORPH_OPEN, kernel)
    profile = _above_floor(opened.sum(axis=along).astype(np.float64), period)
    peaks = _peaks(profile, period)
    if len(peaks) < MIN_CELLS + 1:
        return None
    heights = np.sort(profile[peaks])
    strong = float(np.median(heights[len(heights) // 2 :]))
    if strong <= 0:
        return None
    tall = peaks[profile[peaks] >= LINE_SHARE * strong]
    walked = _longest_chain(profile, tall, period)
    if len(walked) < MIN_CELLS + 1:
        return None
    chain = np.asarray(walked)
    found = np.isin(chain, tall)
    if np.count_nonzero(found) < 2:
        return None
    seen = chain[found]
    index = np.flatnonzero(found).astype(np.float64)
    centers = np.array([_center(profile, int(peak), period) for peak in seen])
    # The strong lines (bold lines, the border) set the spacing, so a few
    # faint peaks in the wrong place do not make it drift.
    weights = np.sqrt(profile[seen])
    step, first = (float(value) for value in np.polyfit(index, centers, 1, w=weights))
    if step <= 0:
        return None
    return _snap(profile, tall, first, step, period)


def _snap(
    profile: FloatArray,
    tall: npt.NDArray[np.intp],
    first: float,
    step: float,
    period: float,
) -> _Chain | None:
    """Put lines on an even lattice and keep its longest unbroken stretch.

    Each place of the lattice takes the tall peak next to it, if any. The
    stretch kept has at most MAX_GAP places in a row without a peak, and
    starts and ends with a peak.
    """
    low = math.ceil(-first / step)
    high = math.floor((len(profile) - 1 - first) / step)
    expected = first + step * np.arange(low, high + 1)
    nearest = np.searchsorted(tall, expected)
    peaks = np.full(len(expected), -1, dtype=np.int64)
    for place, value in enumerate(expected):
        options = tall[max(0, nearest[place] - 1) : nearest[place] + 1]
        if len(options) == 0:
            continue
        best = int(options[np.argmin(np.abs(options - value))])
        if abs(best - value) <= SEARCH_SHARE * period:
            peaks[place] = best
    found = peaks >= 0
    runs: list[tuple[int, int]] = []
    start = last = -1
    for place in np.flatnonzero(found).tolist():
        if start < 0 or place - last > MAX_GAP + 1:
            if start >= 0:
                runs.append((start, last))
            start = place
        last = place
    if start >= 0:
        runs.append((start, last))
    if not runs:
        return None
    begin, end = max(
        runs,
        key=lambda run: float(
            profile[peaks[run[0] : run[1] + 1][found[run[0] : run[1] + 1]]].sum()
        ),
    )
    positions = np.array(
        [
            _center(profile, int(peaks[place]), period)
            if found[place]
            else float(expected[place])
            for place in range(begin, end + 1)
        ]
    )
    return _Chain(positions, found[begin : end + 1].copy(), profile, period)


def _above_floor(profile: FloatArray, period: float) -> FloatArray:
    """Remove the slowly changing level under the peaks, such as noise."""
    reach = max(1, round(period / 2))
    padded = np.pad(profile, reach, mode="edge")
    windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1)
    return np.maximum(profile - np.median(windows, axis=1), 0.0)


def _peaks(profile: FloatArray, period: float) -> npt.NDArray[np.intp]:
    """Local maxima of the projection, a good part of a cell apart."""
    reach = max(1, int(period * 0.4))
    padded = np.pad(profile, reach, mode="constant")
    widest = np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1).max(1)
    return np.flatnonzero((profile >= widest) & (profile > 0))


def _longest_chain(
    profile: FloatArray, tall: npt.NDArray[np.intp], period: float
) -> list[int]:
    """Return the longest run of tall peaks one cell apart.

    The run is followed both ways from each of the tallest peaks.
    """
    if len(tall) == 0:
        return []
    starts = tall[np.argsort(profile[tall])[::-1]][:START_PEAKS]
    best: list[int] = []
    for start in starts:
        backward = _walk(tall, int(start), period, -1)
        forward = _walk(tall, int(start), period, 1)
        chain = backward[::-1] + forward[1:]
        if len(chain) > len(best):
            best = chain
    return best


def _walk(tall: npt.NDArray[np.intp], start: int, period: float, way: int) -> list[int]:
    """Follow tall peaks one cell apart from a start peak, in one direction.

    Up to MAX_GAP faint lines are skipped when the line after them is
    there, so a few lines lost under a watermark or a dark color do not cut
    the grid short. The skipped lines are filled in evenly.
    """
    chain = [start]
    step = period
    while True:
        found = None
        skip = 1
        for skip in range(1, MAX_GAP + 2):
            expected = chain[-1] + way * step * skip
            near = tall[np.abs(tall - expected) <= SEARCH_SHARE * period]
            if len(near) > 0:
                found = int(near[np.argmin(np.abs(near - expected))])
                break
        if found is None:
            return chain
        last = chain[-1]
        gap = (found - last) / skip
        chain.extend(round(last + gap * k) for k in range(1, skip))
        chain.append(found)
        step = abs(chain[-1] - chain[0]) / (len(chain) - 1)


def _center(profile: FloatArray, peak: int, period: float) -> float:
    """Return the weighted center of a peak, to a fraction of a pixel."""
    reach = max(1, int(period * 0.25))
    low, high = max(0, peak - reach), min(len(profile), peak + reach + 1)
    window = profile[low:high]
    weights = window - window.min()
    if weights.sum() <= 0:
        return float(peak)
    return float(low + np.sum(np.arange(len(window)) * weights) / weights.sum())


def _trim(
    rows: _Chain, cols: _Chain, across: Evidence, down: Evidence
) -> tuple[_Chain, _Chain]:
    """Drop end lines that do not cross the whole grid.

    Grid lines run from one side of the grid to the other. Numbers in the
    margins and the lines of a legend can repeat at the same spacing, but
    only for a short stretch, so they are cut off here.
    """
    for _ in range(TRIM_ROUNDS):
        new_rows = _trim_chain(rows, cols, across, along=1)
        new_cols = _trim_chain(cols, new_rows, down, along=0)
        if len(new_rows) == len(rows) and len(new_cols) == len(cols):
            break
        rows, cols = new_rows, new_cols
    return rows, cols


def _trim_chain(chain: _Chain, other: _Chain, evidence: Evidence, along: int) -> _Chain:
    """Drop the end lines of a chain that cover little of the other chain."""
    low = max(0, math.floor(other.positions[0]))
    high = min(evidence.shape[along], math.ceil(other.positions[-1]) + 1)
    if high - low < 2 or len(chain) < 2 or not chain.found.any():
        return chain
    spans = np.array(
        [_span(evidence, position, low, high, along) for position in chain.positions]
    )
    typical = float(np.median(spans[chain.found]))
    keep = np.flatnonzero(spans >= TRIM_SHARE * typical)
    if len(keep) == 0:
        return chain
    start, end = _drop_stragglers(chain.found, spans >= STRAGGLER_SHARE * typical)
    start, end = max(start, int(keep[0])), min(end, int(keep[-1]))
    if end - start < MIN_CELLS:
        return chain
    return chain.cut(start, end)


def _drop_stragglers(
    found: npt.NDArray[np.bool_], full: npt.NDArray[np.bool_]
) -> tuple[int, int]:
    """Return the first and last lines to keep, leaving out stragglers.

    Lines lost inside the grid are filled in, but one or two lines beyond
    such a gap at either end, shorter than the grid lines, are more likely
    a frame or a legend than part of the grid.

    Args:
        found: Whether each line of the chain was seen.
        full: Whether each line runs across about the whole grid.

    Returns:
        The first and the last line to keep.
    """
    start, end = 0, len(found) - 1
    seen = np.flatnonzero(found)
    for place in range(len(seen) - 1):
        lonely = seen[place + 1] - seen[place] - 1 >= STRAGGLER_GAP
        before, after = seen[: place + 1], seen[place + 1 :]
        if lonely and len(before) <= STRAGGLER_LINES and not full[before].all():
            start = int(seen[place + 1])
        if lonely and len(after) <= STRAGGLER_LINES and not full[after].all():
            end = int(seen[place])
            break
    return start, end


def _span(
    evidence: Evidence, position: float, low: int, high: int, along: int
) -> float:
    """Share of the stretch from low to high where a line runs at position."""
    center = round(position)
    size = evidence.shape[1 - along]
    start, stop = max(0, center - 1), min(size, center + 2)
    if start >= stop:
        return 0.0
    if along == 1:
        strip = evidence[start:stop, low:high].max(axis=0)
    else:
        strip = evidence[low:high, start:stop].max(axis=1)
    return float(np.mean(strip >= SPAN_LEVEL))


def _summarize(chain: _Chain) -> _Axis | None:
    """Fit evenly spaced lines to a chain and grade how well they fit.

    The grade is the worst of four measures, each from 0 to 1: lines where
    the fit puts them (regularity), nothing halfway between lines
    (contrast), few lines filled in (coverage) and every second line as
    strong as the others (evenness; half a cell gives weak lines between
    the real ones).
    """
    if len(chain) < MIN_CELLS + 1 or np.count_nonzero(chain.found) < 2:
        return None
    index = np.flatnonzero(chain.found).astype(np.float64)
    centers = chain.positions[chain.found]
    step, first = (float(value) for value in np.polyfit(index, centers, 1))
    if step <= 0:
        return None
    residual = centers - (first + step * index)
    spread = float(np.sqrt(np.mean(np.square(residual))))
    regularity = max(0.0, 1.0 - spread / (SPACING_TOLERANCE * step))

    profile = chain.profile
    last = len(profile) - 1
    lines = np.clip(np.rint(chain.positions).astype(np.int64), 0, last)
    middles = first + step * (np.arange(len(chain) - 1) + 0.5)
    middles_at = np.clip(np.rint(middles).astype(np.int64), 0, last)
    line_level = float(np.mean(profile[lines]))
    between = float(np.mean(profile[middles_at]))
    contrast = max(0.0, 1.0 - between / line_level) if line_level > 0 else 0.0

    coverage = float(np.mean(chain.found))
    heights = profile[lines]
    even, odd = float(np.median(heights[0::2])), float(np.median(heights[1::2]))
    evenness = min(1.0, min(even, odd) / max(even, odd) / EVEN_SHARE) if even else 0.0

    quality = min(regularity, contrast, coverage, evenness)
    return _Axis(first, step, len(chain), quality)


def _completeness(
    axis: _Axis, crossing: _Chain, evidence: Evidence, along: int
) -> float:
    """Tell whether the crossing lines stop where this axis says the grid ends.

    When faint lines are lost at one end of the grid, the lines that cross
    them keep going past the end that was found. Past the real border there
    is only paper or digits.

    Args:
        axis: The lines of one direction, giving where the grid starts and
            ends along it.
        crossing: The lines of the other direction.
        evidence: Line scores of the crossing lines.
        along: 0 when the crossing lines are vertical, 1 when horizontal.

    Returns:
        1 when the crossing lines stop at both ends, less when they go on.
    """
    length = evidence.shape[along]
    inside = _mean_span(evidence, crossing, axis.first, axis.last, along, length)
    if inside <= 0:
        return 0.0
    reach = OVERRUN_CELLS * axis.step
    gap = OVERRUN_START * axis.step
    # A chart cropped at the grid has lines running off the image edge. A
    # line one cell further out must be far enough inside the image to be
    # seen; if it is not, no line can be missing there and that side tells
    # nothing.
    room = axis.step + max(RIDGE_STEPS)
    before = (
        _mean_span(
            evidence, crossing, axis.first - reach, axis.first - gap, along, length
        )
        if axis.first >= room
        else 0.0
    )
    after = (
        _mean_span(
            evidence, crossing, axis.last + gap, axis.last + reach, along, length
        )
        if length - 1 - axis.last >= room
        else 0.0
    )
    return max(0.0, 1.0 - max(before, after) / inside / OVERRUN_SHARE)


def _mean_span(
    evidence: Evidence,
    crossing: _Chain,
    low: float,
    high: float,
    along: int,
    length: int,
) -> float:
    """Mean share of the stretch from low to high covered by crossing lines."""
    start, stop = max(0, math.floor(low)), min(length, math.ceil(high))
    if stop - start < 1:
        return 0.0
    positions = crossing.positions[crossing.found]
    return float(
        np.mean(
            [_span(evidence, position, start, stop, along) for position in positions]
        )
    )


def _multiple(step: float, periods: list[float]) -> bool:
    """Tell whether a cell size is two or more times a smaller candidate."""
    for smaller in periods:
        ratio = step / smaller
        if ratio >= MULTIPLE_FROM - MULTIPLE_TOLERANCE and (
            abs(ratio - round(ratio)) <= MULTIPLE_TOLERANCE * ratio
        ):
            return True
    return False


def _confidence(rows: _Axis, cols: _Axis) -> float:
    """Combine both directions: the worse one, and how square the cells are."""
    ratio = min(rows.step, cols.step) / max(rows.step, cols.step)
    square = max(0.0, 1.0 - (1.0 - ratio) / SQUARE_TOLERANCE)
    return min(square, rows.quality, cols.quality)
