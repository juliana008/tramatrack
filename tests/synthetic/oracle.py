"""Reference reader and scores for the regression suite.

The reference reader is told where the grid is (the ground truth corners)
and only has to read each cell. It shows that the ground truth still holds
after a distortion, and it sets the floor that the real grid and color
readers of the app must reach on the same cases.
"""

import cv2
import numpy as np
import numpy.typing as npt

from synthetic.generator import FABRIC, WHITE, RgbImage, SyntheticChart

SAMPLES = 7
INNER_START = 0.2
INNER_END = 0.8
INK_LEVEL = 140.0


def even_out_lighting(
    image: RgbImage, corners: npt.NDArray[np.float64], cell_px: float
) -> npt.NDArray[np.float64]:
    """Divide the image by the paper white, as seen in the margins.

    The margins around the grid are blank paper. The brightest pixel of each
    small block there gives the paper level at that spot, and a smooth
    surface fitted to those levels gives the paper level inside the grid.

    Args:
        image: The chart image.
        corners: The grid corners in the image.
        cell_px: Size of a cell, to size the blocks.

    Returns:
        The image in levels of 0 to 255, with the paper close to 255.
    """
    height, width = image.shape[:2]
    block = max(4, round(cell_px))
    gray = image.astype(np.float64).mean(axis=-1)
    outline = corners.astype(np.float32).reshape(-1, 1, 2)
    xs: list[float] = []
    ys: list[float] = []
    levels: list[float] = []
    for top in range(0, height - block + 1, block):
        for left in range(0, width - block + 1, block):
            center = (left + block / 2, top + block / 2)
            if cv2.pointPolygonTest(outline, center, True) > -block:
                continue
            xs.append(center[0] / width)
            ys.append(center[1] / height)
            levels.append(float(gray[top : top + block, left : left + block].max()))
    x, y = np.asarray(xs), np.asarray(ys)
    terms = np.stack([np.ones_like(x), x, y, x * x, x * y, y * y], axis=1)
    weights, *_ = np.linalg.lstsq(terms, np.asarray(levels), rcond=None)
    grid_y, grid_x = np.mgrid[0:height, 0:width]
    grid_x = grid_x / width
    grid_y = grid_y / height
    paper = (
        weights[0]
        + weights[1] * grid_x
        + weights[2] * grid_y
        + weights[3] * grid_x * grid_x
        + weights[4] * grid_x * grid_y
        + weights[5] * grid_y * grid_y
    )
    paper = np.clip(paper, 1.0, None)[..., np.newaxis]
    return np.clip(image.astype(np.float64) * 255.0 / paper, 0, 255)


def sample_cells(chart: SyntheticChart) -> npt.NDArray[np.float64]:
    """Sample the inside of every cell, away from the grid lines.

    Args:
        chart: The chart, with its ground truth corners.

    Returns:
        rows x cols x SAMPLES x SAMPLES x 3 color samples.
    """
    rows, cols = chart.rows, chart.cols
    steps = np.linspace(INNER_START, INNER_END, SAMPLES)
    row_pos = (np.arange(rows)[:, None] + steps[None, :]).reshape(-1)
    col_pos = (np.arange(cols)[:, None] + steps[None, :]).reshape(-1)
    y_unit = row_pos[:, None] / rows
    x_unit = col_pos[None, :] / cols
    top_left, top_right, bottom_right, bottom_left = chart.corners
    top = top_left + (top_right - top_left) * x_unit[..., None]
    bottom = bottom_left + (bottom_right - bottom_left) * x_unit[..., None]
    points = top + (bottom - top) * y_unit[..., None]
    map_x = points[..., 0].astype(np.float32)
    map_y = points[..., 1].astype(np.float32)
    image = even_out_lighting(chart.image, chart.corners, chart.cell_px).astype(
        np.float32
    )
    sampled = cv2.remap(
        image, map_x, map_y, cv2.INTER_LINEAR, borderValue=(255.0, 255.0, 255.0)
    )
    grid = np.asarray(sampled, dtype=np.float64)
    return grid.reshape(rows, SAMPLES, cols, SAMPLES, 3).transpose(0, 2, 1, 3, 4)


def read_colors(chart: SyntheticChart) -> npt.NDArray[np.int16]:
    """Read the thread of each cell from its color.

    Each cell takes the palette color, or the white fabric, nearest to the
    median of its samples.

    Args:
        chart: A chart drawn with colors.

    Returns:
        The thread index of each cell, FABRIC for fabric.
    """
    samples = sample_cells(chart)
    medians = np.median(samples.reshape(chart.rows, chart.cols, -1, 3), axis=2)
    choices = np.array([WHITE, *(thread.rgb for thread in chart.palette)], float)
    distances = np.linalg.norm(medians[..., None, :] - choices, axis=-1)
    return (distances.argmin(axis=-1) - 1).astype(np.int16)


def read_stitched(chart: SyntheticChart) -> npt.NDArray[np.bool_]:
    """Tell which cells carry ink, for charts drawn with symbols only.

    Args:
        chart: A chart drawn with symbols on white.

    Returns:
        True for each cell with a symbol.
    """
    gray = sample_cells(chart).mean(axis=-1)
    darkest = gray.reshape(chart.rows, chart.cols, -1).min(axis=-1)
    return np.asarray(darkest < INK_LEVEL)


def cell_accuracy(
    expected: npt.NDArray[np.generic], found: npt.NDArray[np.generic]
) -> float:
    """Return the share of cells read right.

    Args:
        expected: The ground truth, one value per cell.
        found: What a reader found, with the same shape.

    Returns:
        A number from 0 to 1.

    Raises:
        ValueError: When the shapes differ.
    """
    if expected.shape != found.shape:
        raise ValueError(f"shape {found.shape} differs from {expected.shape}")
    return float(np.mean(expected == found))


def grouping_accuracy(
    expected: npt.NDArray[np.generic], found: npt.NDArray[np.generic]
) -> float:
    """Return the share of cells grouped right by a reader that names no thread.

    Each group found stands for the thread most of its cells belong to. A
    thread split into several groups only counts its largest group as
    right, so finding too many colors costs as much as finding too few.

    Args:
        expected: The ground truth, one thread per cell.
        found: The group a reader put each cell in, with the same shape.

    Returns:
        A number from 0 to 1.

    Raises:
        ValueError: When the shapes differ.
    """
    if expected.shape != found.shape:
        raise ValueError(f"shape {found.shape} differs from {expected.shape}")
    best: dict[object, int] = {}
    for group in np.unique(found):
        threads, counts = np.unique(expected[found == group], return_counts=True)
        thread = threads[counts.argmax()].item()
        best[thread] = max(best.get(thread, 0), int(counts.max()))
    return sum(best.values()) / expected.size


def corner_error(
    expected: npt.NDArray[np.float64], found: npt.NDArray[np.float64]
) -> float:
    """Return the largest distance, in pixels, between matching corners."""
    return float(np.linalg.norm(expected - found, axis=-1).max())


def stitched(cells: npt.NDArray[np.int16]) -> npt.NDArray[np.bool_]:
    """Tell which cells are stitched, from the thread index of each cell."""
    return np.asarray(cells != FABRIC)
