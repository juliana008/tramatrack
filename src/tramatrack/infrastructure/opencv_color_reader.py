"""ColorReader that reads and groups cell colors with OpenCV and NumPy (RF10).

Reading the cells:

1. Paper level. The margins around the grid are blank paper. The brightest
   pixel of each small block there gives the paper level at that spot, and
   a smooth surface fitted to those levels gives the paper level inside the
   grid, so a shadow or a dim corner does not change the colors.
2. Samples. Each cell is sampled on a small lattice away from its edges, so
   the grid lines are left out, and the median of the samples is its tone.
   A symbol printed over the cell covers less than half of it, so the median
   keeps the background color.

Grouping the tones, in CIELAB, where distances follow what the eye sees:

1. Seeds. The tone with the most cells around it starts a group, and every
   tone within the tolerance joins it. This repeats until every tone has a
   group.
2. Refinement. Each tone moves to the nearest group, groups move to the mean
   of their tones, and groups closer than the tolerance are merged, until
   nothing changes.

Cells in doubt (RF53):

1. Between two colors. The tone of the cell is almost as close to another
   color as to its own.
2. Rare colors. A color of only a few cells, near another color, is often a
   stain or a watermark over a cell, so its cells are in doubt.
"""

import cv2
import numpy as np
import numpy.typing as npt

from tramatrack.application.chart_import import ChartImage
from tramatrack.application.color_identification import CellSamples
from tramatrack.domain.colors import CellDoubt, ChartColors
from tramatrack.domain.grid import Grid

FloatArray = npt.NDArray[np.float64]
IntArray = npt.NDArray[np.intp]

SAMPLES = 7
"""Samples per cell along each side."""
INNER_START = 0.2
INNER_END = 0.8
"""The samples cover this part of the cell, away from the grid lines."""

MIN_BLOCK_PX = 4
MIN_PAPER_BLOCKS = 12
"""Fewer blank margin blocks than this leave the lighting as it is."""
OUTLIER_LEVELS = 20.0
"""Margin blocks this far below the fitted paper (a legend, a title) are
dropped before fitting again."""
MIN_PAPER_LEVEL = 80.0
"""A paper level this dark is not paper: the lighting is left as it is."""

QUANTUM = 0.5
"""Tones closer than this, in Delta E, are handled as one to save time."""
MAX_ROUNDS = 20

DOUBT_SHARE = 0.4
"""A cell is in doubt when its tone has come this share of the way from its
color to the nearest other one (half the way is right between them)."""
MIN_DOUBT_DELTA = 2.0
"""A tone this close to its color, in Delta E, is never in doubt."""
RARE_CELLS = 10
"""A color of this many cells or fewer may be a stain or a misread tone."""
NEAR_TOLERANCES = 3.0
"""A rare color puts its cells in doubt when another color is within this
many tolerances of it."""


class OpenCvColorReader:
    """Read the tone of each cell and group alike tones into colors."""

    def sample(self, chart: ChartImage, grid: Grid) -> CellSamples:
        """Read the tone inside each cell of the grid.

        Args:
            chart: The chart as pixels.
            grid: Where the cells lie on the chart.

        Returns:
            One tone per cell, with the paper evened out to white.
        """
        map_x, map_y = _sample_points(grid)
        sampled = cv2.remap(
            chart.pixels,
            map_x,
            map_y,
            cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=(255, 255, 255),
        )
        tones = np.asarray(sampled, dtype=np.float64)
        paper = _paper_level(chart, grid, map_x, map_y)
        if paper is not None:
            tones = np.clip(tones * 255.0 / paper[..., np.newaxis], 0.0, 255.0)
        rows, cols = grid.rows, grid.cols
        cells = tones.reshape(rows, SAMPLES, cols, SAMPLES, 3).transpose(0, 2, 1, 3, 4)
        medians = np.median(cells.reshape(rows, cols, SAMPLES * SAMPLES, 3), axis=2)
        return CellSamples(np.asarray(medians, dtype=np.float64))

    def group(self, samples: CellSamples, tolerance: float) -> ChartColors:
        """Group alike tones into colors.

        Args:
            samples: The tone of each cell.
            tolerance: Largest color difference (CIELAB Delta E) of tones
                that may end up as one color.

        Returns:
            The colors, the color of each cell and the cells in doubt.
        """
        rgb = samples.rgb.reshape(-1, 3)
        lab = _to_lab(rgb)
        bins, inverse, weights = np.unique(
            np.round(lab / QUANTUM), axis=0, return_inverse=True, return_counts=True
        )
        tones = bins * QUANTUM
        labels = _cluster(tones, weights.astype(np.float64), tolerance)
        cell_labels = labels[inverse.reshape(-1)]
        palette = []
        for group in range(int(cell_labels.max()) + 1):
            members = rgb[cell_labels == group]
            red, green, blue = (int(round(v)) for v in np.median(members, axis=0))
            palette.append((red, green, blue))
        cells = cell_labels.reshape(samples.rows, samples.cols)
        return ChartColors(
            palette=tuple(palette),
            cells=tuple(tuple(int(index) for index in row) for row in cells.tolist()),
            doubts=_doubts(lab, cell_labels, tolerance, samples.cols),
        )


def _sample_points(grid: Grid) -> tuple[npt.NDArray[np.float32], ...]:
    """Return where to sample each cell, as maps for cv2.remap."""
    steps = np.linspace(INNER_START, INNER_END, SAMPLES)
    row_pos = (np.arange(grid.rows)[:, None] + steps[None, :]).reshape(-1)
    col_pos = (np.arange(grid.cols)[:, None] + steps[None, :]).reshape(-1)
    v = (row_pos / grid.rows)[:, None, None]
    u = (col_pos / grid.cols)[None, :, None]
    top_left, top_right, bottom_right, bottom_left = (
        np.asarray(corner, dtype=np.float64) for corner in grid.corners
    )
    top = top_left + (top_right - top_left) * u
    bottom = bottom_left + (bottom_right - bottom_left) * u
    points = top + (bottom - top) * v
    return points[..., 0].astype(np.float32), points[..., 1].astype(np.float32)


def _paper_level(
    chart: ChartImage,
    grid: Grid,
    map_x: npt.NDArray[np.float32],
    map_y: npt.NDArray[np.float32],
) -> FloatArray | None:
    """Return the paper level at each sample point, or None if unknown.

    Args:
        chart: The chart as pixels.
        grid: Where the grid lies, to keep to the margins around it.
        map_x: x of each sample point.
        map_y: y of each sample point.

    Returns:
        The paper level, from 1 to 255, at each sample point, or None when
        the margins are too small or too dark to tell.
    """
    height, width = chart.height, chart.width
    block = max(MIN_BLOCK_PX, round(min(grid.cell_width, grid.cell_height)))
    block_rows, block_cols = height // block, width // block
    if block_rows < 1 or block_cols < 1:
        return None
    gray = chart.pixels.astype(np.float32).mean(axis=-1)
    crop = (slice(0, block_rows * block), slice(0, block_cols * block))
    levels = gray[crop].reshape(block_rows, block, block_cols, block).max(axis=(1, 3))

    outline = np.zeros((height, width), dtype=np.uint8)
    corners = np.round(np.asarray(grid.corners)).astype(np.int32)
    cv2.fillPoly(outline, [corners], 255)
    kernel = np.ones((2 * block + 1, 2 * block + 1), dtype=np.uint8)
    near = cv2.dilate(outline, kernel)[crop]
    near_grid = near.reshape(block_rows, block, block_cols, block).max(axis=(1, 3))
    free = near_grid == 0
    if np.count_nonzero(free) < MIN_PAPER_BLOCKS:
        return None

    block_y, block_x = np.nonzero(free)
    xs = (block_x + 0.5) * block / width
    ys = (block_y + 0.5) * block / height
    values = levels[free].astype(np.float64)
    keep = np.ones(len(values), dtype=bool)
    weights = np.zeros(6)
    for _ in range(2):
        if np.count_nonzero(keep) < MIN_PAPER_BLOCKS:
            return None
        weights, *_ = np.linalg.lstsq(
            _surface_terms(xs[keep], ys[keep]), values[keep], rcond=None
        )
        fitted = _surface_terms(xs, ys) @ weights
        keep = values > fitted - OUTLIER_LEVELS
    paper = _surface_terms(map_x / width, map_y / height) @ weights
    if float(paper.min()) < MIN_PAPER_LEVEL:
        return None
    return np.asarray(np.clip(paper, 1.0, 255.0), dtype=np.float64)


def _surface_terms(xs: npt.ArrayLike, ys: npt.ArrayLike) -> FloatArray:
    """Return the terms of a smooth surface (degree two) at each point."""
    x = np.asarray(xs, dtype=np.float64)
    y = np.asarray(ys, dtype=np.float64)
    return np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=-1)


def _to_lab(rgb: FloatArray) -> FloatArray:
    """Convert tones from 0 to 255 RGB to CIELAB."""
    scaled = (rgb / 255.0).astype(np.float32).reshape(-1, 1, 3)
    lab = cv2.cvtColor(scaled, cv2.COLOR_RGB2Lab)
    return np.asarray(lab, dtype=np.float64).reshape(-1, 3)


def _cluster(tones: FloatArray, weights: FloatArray, tolerance: float) -> IntArray:
    """Group tones so that groups are at least the tolerance apart.

    Args:
        tones: Distinct tones in CIELAB.
        weights: Number of cells of each tone.
        tolerance: Least distance between the centers of two groups.

    Returns:
        The group of each tone, numbered from 0.
    """
    centers = _seeds(tones, weights, tolerance)
    labels = _nearest(tones, centers)
    for _ in range(MAX_ROUNDS):
        centers, center_weights = _means(tones, weights, labels)
        centers = _merge_close(centers, center_weights, tolerance)
        new_labels = _nearest(tones, centers)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
    _, labels = np.unique(labels, return_inverse=True)
    return np.asarray(labels.reshape(-1), dtype=np.intp)


def _seeds(tones: FloatArray, weights: FloatArray, tolerance: float) -> FloatArray:
    """Start a group at the densest tone left until every tone has a group."""
    coarse = np.floor(tones / (tolerance / 2))
    _, coarse_index = np.unique(coarse, axis=0, return_inverse=True)
    coarse_index = coarse_index.reshape(-1)
    density = np.bincount(coarse_index, weights=weights)
    order = np.lexsort((-weights, -density[coarse_index]))
    free = np.ones(len(tones), dtype=bool)
    seeds: list[FloatArray] = []
    for index in order:
        if not free[index]:
            continue
        seed = tones[index]
        seeds.append(seed)
        free &= np.linalg.norm(tones - seed, axis=1) > tolerance
        if not free.any():
            break
    return np.asarray(seeds, dtype=np.float64)


def _nearest(tones: FloatArray, centers: FloatArray) -> IntArray:
    """Return the index of the nearest center of each tone."""
    squared = _squared_distances(tones, centers)
    return np.asarray(squared.argmin(axis=1), dtype=np.intp)


def _squared_distances(tones: FloatArray, centers: FloatArray) -> FloatArray:
    """Return the squared distance from each tone to each center."""
    return np.asarray(
        (tones * tones).sum(axis=1)[:, None]
        - 2.0 * tones @ centers.T
        + (centers * centers).sum(axis=1)[None, :],
        dtype=np.float64,
    )


def _means(
    tones: FloatArray, weights: FloatArray, labels: IntArray
) -> tuple[FloatArray, FloatArray]:
    """Return the weighted mean and weight of each group that has tones."""
    used = np.unique(labels)
    centers = np.empty((len(used), 3))
    totals = np.empty(len(used))
    for position, label in enumerate(used):
        members = labels == label
        total = weights[members].sum()
        centers[position] = (tones[members] * weights[members, None]).sum(0) / total
        totals[position] = total
    return centers, totals


def _doubts(
    lab: FloatArray, labels: IntArray, tolerance: float, cols: int
) -> tuple[CellDoubt, ...]:
    """Return the cells whose color is not sure.

    Args:
        lab: The tone of each cell in CIELAB, row by row.
        labels: The color given to each cell.
        tolerance: Largest color difference of tones grouped as one.
        cols: Number of columns of cells.

    Returns:
        The cells in doubt, row by row, each with the nearest other color.
    """
    count = int(labels.max()) + 1
    if count < 2:
        return ()
    sizes = np.bincount(labels, minlength=count)
    sums = [np.bincount(labels, lab[:, axis], count) for axis in range(3)]
    centers = np.stack(sums, axis=1) / sizes[:, None]
    cell = np.arange(len(labels))
    distances = np.sqrt(np.maximum(_squared_distances(lab, centers), 0.0))
    own = distances[cell, labels]
    distances[cell, labels] = np.inf
    others = distances.argmin(axis=1)
    between = (own >= MIN_DOUBT_DELTA) & (
        own > DOUBT_SHARE * (own + distances[cell, others])
    )
    apart = np.linalg.norm(centers[:, None, :] - centers[None, :, :], axis=-1)
    np.fill_diagonal(apart, np.inf)
    rare = (sizes <= RARE_CELLS) & (apart.min(axis=1) <= NEAR_TOLERANCES * tolerance)
    return tuple(
        CellDoubt(int(index) // cols, int(index) % cols, int(others[index]))
        for index in np.flatnonzero(between | rare[labels])
    )


def _merge_close(
    centers: FloatArray, weights: FloatArray, tolerance: float
) -> FloatArray:
    """Merge the closest two groups while any two are within the tolerance."""
    centers, weights = centers.copy(), weights.copy()
    while len(centers) > 1:
        distances = np.linalg.norm(centers[:, None, :] - centers[None, :, :], axis=-1)
        np.fill_diagonal(distances, np.inf)
        first, second = np.unravel_index(int(distances.argmin()), distances.shape)
        if distances[first, second] > tolerance:
            break
        total = weights[first] + weights[second]
        centers[first] = (
            centers[first] * weights[first] + centers[second] * weights[second]
        ) / total
        weights[first] = total
        centers = np.delete(centers, second, axis=0)
        weights = np.delete(weights, second)
    return centers
