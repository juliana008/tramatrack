"""Join the pages of a chart that was split in several pages (RF15).

Each page is cropped of its blank margins. Every pair of pages is then
compared to find where one lies over the other: the best place is the one
where the overlapping pixels are the same. Pages are put on one canvas from
those relative places, so the order and the layout (row, column or tiles)
come from the drawing itself.
"""

from collections import deque
from collections.abc import Sequence

import numpy as np
import numpy.typing as npt

BLANK_BELOW = 245
"""A pixel with every channel at least this bright is blank paper."""

COARSE_SIDE = 1000
"""Pages are searched at a scale where their longest side is about this."""

MIN_STRIP = 6
"""Smallest width and height, in pixels, of an overlap."""

MIN_INK = 100
"""Fewest inked pixels an overlap must have, so that blank areas never match."""

MIN_INK_SHARE = 0.01
"""Fewest inked share of the overlap area."""

MAX_OVERLAP_SHARE = 0.5
"""Largest part of the smaller page that an overlap may cover."""

MAX_MEAN_SQUARE_ERROR = 300.0
"""Largest mean squared difference between the two sides of an overlap."""

MARGIN = 20
"""Blank pixels left around the joined chart."""

Pixels = npt.NDArray[np.uint8]


class StitchingError(ValueError):
    """The pages could not be joined into one chart."""


def crop_blank_margins(page: Pixels) -> Pixels | None:
    """Cut the blank paper around a page.

    Args:
        page: RGB page, height x width x 3.

    Returns:
        The page without blank margins, or None if the page is all blank.
    """
    inked = (page < BLANK_BELOW).any(axis=2)
    rows = np.flatnonzero(inked.any(axis=1))
    cols = np.flatnonzero(inked.any(axis=0))
    if rows.size == 0:
        return None
    return page[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]


def stitch_pages(pages: Sequence[Pixels]) -> Pixels:
    """Join pages into one chart image.

    Args:
        pages: RGB pages, in any order, drawn at the same scale.

    Returns:
        The joined chart, with a small white margin.

    Raises:
        StitchingError: If there is no page with a drawing, or a page does
            not overlap any other in a way that can be told from the pixels.
    """
    cropped = [c for c in (crop_blank_margins(page) for page in pages) if c is not None]
    if not cropped:
        msg = "All pages are blank"
        raise StitchingError(msg)
    places = _place(cropped)
    top = min(y for y, _ in places)
    left = min(x for _, x in places)
    height = (
        max(y + page.shape[0] for (y, _), page in zip(places, cropped, strict=True))
        - top
    )
    width = (
        max(x + page.shape[1] for (_, x), page in zip(places, cropped, strict=True))
        - left
    )
    canvas = np.full((height + 2 * MARGIN, width + 2 * MARGIN, 3), 255, np.uint8)
    for (y, x), page in zip(places, cropped, strict=True):
        y0, x0 = y - top + MARGIN, x - left + MARGIN
        window = canvas[y0 : y0 + page.shape[0], x0 : x0 + page.shape[1]]
        np.minimum(window, page, out=window)
    return canvas


def _place(pages: list[Pixels]) -> list[tuple[int, int]]:
    """Return the (y, x) of every page, the first one at the origin."""
    count = len(pages)
    links: dict[int, list[tuple[int, int, int]]] = {i: [] for i in range(count)}
    inks = [_ink(page) for page in pages]
    for i in range(count):
        for j in range(i + 1, count):
            found = _best_offset(inks[i], inks[j])
            if found is not None:
                dy, dx = found
                links[i].append((j, dy, dx))
                links[j].append((i, -dy, -dx))
    places: dict[int, tuple[int, int]] = {0: (0, 0)}
    queue = deque([0])
    while queue:
        current = queue.popleft()
        y, x = places[current]
        for other, dy, dx in links[current]:
            if other not in places:
                places[other] = (y + dy, x + dx)
                queue.append(other)
    if len(places) != count:
        msg = "A page does not overlap the others"
        raise StitchingError(msg)
    return [places[i] for i in range(count)]


def _ink(page: Pixels) -> npt.NDArray[np.float64]:
    """Return how dark each pixel is: 0 for paper, up to 255 for black."""
    return 255.0 - page.astype(np.float64).mean(axis=2)


def _best_offset(
    a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]
) -> tuple[int, int] | None:
    """Return where the top-left of b lies over a, or None if b does not."""
    scale = max(1, -(-max(a.shape + b.shape) // COARSE_SIDE))
    small_a, small_b = _shrink(a, scale), _shrink(b, scale)
    coarse = _search(small_a, small_b)
    if coarse is None:
        return None
    best: tuple[float, int, int] | None = None
    for dy in range(coarse[0] * scale - scale, coarse[0] * scale + scale + 1):
        for dx in range(coarse[1] * scale - scale, coarse[1] * scale + scale + 1):
            error = _error_at(a, b, dy, dx)
            if error is not None and (best is None or error < best[0]):
                best = (error, dy, dx)
    if best is None or best[0] > MAX_MEAN_SQUARE_ERROR:
        return None
    return best[1], best[2]


def _shrink(ink: npt.NDArray[np.float64], scale: int) -> npt.NDArray[np.float64]:
    if scale == 1:
        return ink
    height, width = ink.shape[0] // scale * scale, ink.shape[1] // scale * scale
    blocks = ink[:height, :width].reshape(height // scale, scale, width // scale, scale)
    return np.asarray(blocks.mean(axis=(1, 3)))


def _overlap(
    a_shape: tuple[int, ...], b_shape: tuple[int, ...], dy: int, dx: int
) -> tuple[int, int, int, int]:
    """Return the overlap as (top, bottom, left, right) in the pixels of a."""
    top, left = max(0, dy), max(0, dx)
    bottom = min(a_shape[0], dy + b_shape[0])
    right = min(a_shape[1], dx + b_shape[1])
    return top, bottom, left, right


def _valid(
    a_shape: tuple[int, ...], b_shape: tuple[int, ...], dy: int, dx: int
) -> bool:
    top, bottom, left, right = _overlap(a_shape, b_shape, dy, dx)
    height, width = bottom - top, right - left
    if height < MIN_STRIP or width < MIN_STRIP:
        return False
    smaller = min(a_shape[0] * a_shape[1], b_shape[0] * b_shape[1])
    return height * width <= MAX_OVERLAP_SHARE * smaller


def _error_at(
    a: npt.NDArray[np.float64], b: npt.NDArray[np.float64], dy: int, dx: int
) -> float | None:
    """Return the mean squared difference of the overlap, or None if invalid."""
    if not _valid(a.shape, b.shape, dy, dx):
        return None
    top, bottom, left, right = _overlap(a.shape, b.shape, dy, dx)
    part_a = a[top:bottom, left:right]
    part_b = b[top - dy : bottom - dy, left - dx : right - dx]
    inked = np.count_nonzero((part_a > 10) | (part_b > 10))
    if inked < max(MIN_INK, MIN_INK_SHARE * part_a.size):
        return None
    return float(np.mean((part_a - part_b) ** 2))


def _search(
    a: npt.NDArray[np.float64], b: npt.NDArray[np.float64]
) -> tuple[int, int] | None:
    """Find the offset of b over a with the smallest difference, by FFT."""
    size = (a.shape[0] + b.shape[0] - 1, a.shape[1] + b.shape[1] - 1)
    ones_a, ones_b = np.ones_like(a), np.ones_like(b)
    mask_a = (a > 10).astype(np.float64)

    def corr(
        f: npt.NDArray[np.float64], g: npt.NDArray[np.float64]
    ) -> npt.NDArray[np.float64]:
        spectrum = np.fft.rfft2(f, size) * np.conj(np.fft.rfft2(g, size))
        return np.asarray(np.fft.irfft2(spectrum, size))

    area = corr(ones_a, ones_b)
    squares = corr(a * a, ones_b) + corr(ones_a, b * b) - 2 * corr(a, b)
    ink_a = corr(mask_a, ones_b)
    ink_b = corr(ones_a, (b > 10).astype(np.float64))
    with np.errstate(divide="ignore", invalid="ignore"):
        error = squares / area
    rows = np.arange(size[0])
    cols = np.arange(size[1])
    dys = np.where(rows < a.shape[0], rows, rows - size[0])
    dxs = np.where(cols < a.shape[1], cols, cols - size[1])
    top = np.maximum(0, dys)[:, None]
    bottom = np.minimum(a.shape[0], dys + b.shape[0])[:, None]
    left = np.maximum(0, dxs)[None, :]
    right = np.minimum(a.shape[1], dxs + b.shape[1])[None, :]
    height, width = bottom - top, right - left
    smaller = min(a.size, b.size)
    ok = (
        (height >= MIN_STRIP)
        & (width >= MIN_STRIP)
        & (area <= MAX_OVERLAP_SHARE * smaller)
        & ((ink_a + ink_b) >= np.maximum(MIN_INK / 4, MIN_INK_SHARE * area))
    )
    score = np.where(ok, error + 1e-6 * area, np.inf)
    index = int(np.argmin(score))
    if not np.isfinite(score.flat[index]):
        return None
    row, col = divmod(index, size[1])
    return int(dys[row]), int(dxs[col])
