"""Build synthetic charts with a known ground truth and degrade them.

A chart is a grid of cells. Each cell is either fabric (left blank) or one
thread of the palette, drawn as a filled color, a symbol, or both. Thick lines
mark every tenth cell and the margins carry the cell numbers, like printed
charts do. The degradations copy what happens to a real chart on its way into
the app: rotation, blur, JPEG compression, a watermark, uneven lighting and
sensor noise.
"""

import io
import math
from dataclasses import dataclass, field
from enum import StrEnum

import cv2
import numpy as np
import numpy.typing as npt
from PIL import Image, ImageDraw, ImageFont

RgbImage = npt.NDArray[np.uint8]
Rgb = tuple[int, int, int]

FABRIC = -1
WHITE: Rgb = (255, 255, 255)
BLACK: Rgb = (0, 0, 0)
THIN_LINE: Rgb = (110, 110, 110)
SYMBOLS = "XO+#*%@&SV=/K>TZ"

MIN_DISTANCE = 70.0
CLOSE_DISTANCE = 22.0
MAX_TRIES = 10_000


class Style(StrEnum):
    """How the cells of a chart show their thread."""

    COLOR = "color"
    SYMBOLS = "symbols"
    COLOR_SYMBOLS = "color_symbols"


@dataclass(frozen=True)
class Thread:
    """One thread of the palette: its color and its symbol."""

    rgb: Rgb
    symbol: str


@dataclass(frozen=True)
class ChartSpec:
    """What to draw: grid size, palette and look of the chart."""

    rows: int = 30
    cols: int = 40
    colors: int = 6
    cell_px: int = 16
    margin_px: int = 48
    bold_every: int = 10
    style: Style = Style.COLOR
    close_colors: bool = False
    fabric_share: float = 0.3
    seed: int = 0


@dataclass(frozen=True)
class Distortion:
    """How to degrade a clean chart. The defaults change nothing.

    Attributes:
        rotation_deg: Counterclockwise rotation, in degrees.
        blur_sigma: Gaussian blur, in pixels.
        jpeg_quality: JPEG quality from 1 to 95, or None for no compression.
        watermark: Text written across the chart, or None.
        lighting: How much darker the far corner gets, from 0 (even light)
            to below 1.
        noise_sigma: Gaussian noise, in levels of 0 to 255.
    """

    rotation_deg: float = 0.0
    blur_sigma: float = 0.0
    jpeg_quality: int | None = None
    watermark: str | None = None
    lighting: float = 0.0
    noise_sigma: float = 0.0


@dataclass(frozen=True)
class SyntheticChart:
    """A generated chart and its ground truth.

    Attributes:
        image: The chart as an RGB image, height x width x 3.
        palette: The threads, indexed by the values in cells.
        cells: Thread index of each cell, rows x cols, FABRIC for fabric.
        corners: Outer corners of the grid in image pixels, as x and y, in
            the order top left, top right, bottom right, bottom left.
        spec: What was drawn.
        distortion: How it was degraded.
    """

    image: RgbImage
    palette: tuple[Thread, ...]
    cells: npt.NDArray[np.int16]
    corners: npt.NDArray[np.float64]
    spec: ChartSpec
    distortion: Distortion = field(default_factory=Distortion)

    @property
    def rows(self) -> int:
        """Number of rows of the grid."""
        return int(self.cells.shape[0])

    @property
    def cols(self) -> int:
        """Number of columns of the grid."""
        return int(self.cells.shape[1])

    @property
    def cell_px(self) -> float:
        """Width of a cell in image pixels."""
        top_left, top_right = self.corners[0], self.corners[1]
        return float(np.linalg.norm(top_right - top_left)) / self.cols

    def cell_point(
        self, row: float, col: float, u: float = 0.5, v: float = 0.5
    ) -> tuple[float, float]:
        """Return the image position of a point inside a cell.

        Args:
            row: Row of the cell.
            col: Column of the cell.
            u: Horizontal position inside the cell, from 0 to 1.
            v: Vertical position inside the cell, from 0 to 1.

        Returns:
            The x and y of the point in image pixels.
        """
        x = (col + u) / self.cols
        y = (row + v) / self.rows
        top_left, top_right, bottom_right, bottom_left = self.corners
        top = top_left + (top_right - top_left) * x
        bottom = bottom_left + (bottom_right - bottom_left) * x
        point = top + (bottom - top) * y
        return float(point[0]), float(point[1])


def color_distance(first: Rgb, second: Rgb) -> float:
    """Return the Euclidean distance between two RGB colors."""
    return math.dist(first, second)


def make_palette(
    count: int, close_colors: bool, rng: np.random.Generator
) -> tuple[Thread, ...]:
    """Pick distinct thread colors, far from the white fabric.

    Args:
        count: Number of threads, at most the number of symbols.
        close_colors: When True, every second color is a near shade of the
            color before it, CLOSE_DISTANCE away.
        rng: Source of randomness.

    Returns:
        The threads, each with its own symbol.

    Raises:
        ValueError: When the colors cannot be picked.
    """
    if not 1 <= count <= len(SYMBOLS):
        raise ValueError(f"count must be between 1 and {len(SYMBOLS)}")
    colors: list[Rgb] = []
    for _ in range(MAX_TRIES):
        if len(colors) == count:
            break
        shade_of = colors[-1] if close_colors and len(colors) % 2 == 1 else None
        if shade_of is None:
            candidate = random_color(rng)
            others = colors
        else:
            candidate = near_shade(shade_of, rng)
            others = colors[:-1]
        if candidate is None:
            continue
        if color_distance(candidate, WHITE) < MIN_DISTANCE:
            continue
        if any(color_distance(candidate, other) < MIN_DISTANCE for other in others):
            continue
        colors.append(candidate)
    else:
        raise ValueError("could not pick distinct colors")
    return tuple(
        Thread(rgb=rgb, symbol=symbol)
        for rgb, symbol in zip(colors, SYMBOLS, strict=False)
    )


def random_color(rng: np.random.Generator) -> Rgb:
    """Return a random color, away from pure black and pure white."""
    red, green, blue = (int(value) for value in rng.integers(30, 226, size=3))
    return red, green, blue


def near_shade(base: Rgb, rng: np.random.Generator) -> Rgb | None:
    """Return a color CLOSE_DISTANCE away from base, or None off the cube."""
    direction = rng.normal(size=3)
    direction /= np.linalg.norm(direction)
    shade = np.asarray(base, dtype=np.float64) + direction * CLOSE_DISTANCE
    if shade.min() < 0 or shade.max() > 255:
        return None
    red, green, blue = (int(round(value)) for value in shade)
    return red, green, blue


def make_cells(
    rows: int, cols: int, colors: int, fabric_share: float, rng: np.random.Generator
) -> npt.NDArray[np.int16]:
    """Lay out the threads in blocks, with some cells left as fabric.

    Args:
        rows: Number of rows.
        cols: Number of columns.
        colors: Number of threads. Every thread is used at least once.
        fabric_share: Share of cells left as fabric, at most.
        rng: Source of randomness.

    Returns:
        The thread index of each cell, FABRIC for fabric.
    """
    if rows * cols < colors:
        raise ValueError("the grid has fewer cells than colors")
    cells = np.full((rows, cols), FABRIC, dtype=np.int16)
    target = round(rows * cols * (1 - fabric_share))
    while np.count_nonzero(cells != FABRIC) < target:
        height = int(rng.integers(1, max(1, rows // 4) + 1))
        width = int(rng.integers(1, max(1, cols // 4) + 1))
        top = int(rng.integers(0, rows - height + 1))
        left = int(rng.integers(0, cols - width + 1))
        cells[top : top + height, left : left + width] = rng.integers(0, colors)
    positions = rng.choice(rows * cols, size=colors, replace=False)
    for index, position in enumerate(positions):
        cells.flat[position] = index
    return cells


def ink_for(background: Rgb) -> Rgb:
    """Return black or white, whichever reads better on the background."""
    red, green, blue = background
    luminance = 0.299 * red + 0.587 * green + 0.114 * blue
    return BLACK if luminance > 140 else WHITE


def grid_corners(spec: ChartSpec) -> npt.NDArray[np.float64]:
    """Return the grid corners of a clean chart, in pixels.

    Args:
        spec: What is drawn.

    Returns:
        Top left, top right, bottom right and bottom left, as x and y.
    """
    left = top = float(spec.margin_px)
    right = left + spec.cols * spec.cell_px
    bottom = top + spec.rows * spec.cell_px
    return np.array(
        [[left, top], [right, top], [right, bottom], [left, bottom]],
        dtype=np.float64,
    )


def render(
    spec: ChartSpec, palette: tuple[Thread, ...], cells: npt.NDArray[np.int16]
) -> RgbImage:
    """Draw a clean chart.

    Args:
        spec: What to draw.
        palette: The threads.
        cells: Thread index of each cell.

    Returns:
        The chart as an RGB image.
    """
    cell, margin = spec.cell_px, spec.margin_px
    rows, cols = cells.shape
    size = (cols * cell + 2 * margin, rows * cell + 2 * margin)
    image = Image.new("RGB", size, WHITE)
    draw = ImageDraw.Draw(image)
    symbol_font = ImageFont.load_default(size=max(6, round(cell * 0.7)))
    for row in range(rows):
        for col in range(cols):
            index = int(cells[row, col])
            if index == FABRIC:
                continue
            thread = palette[index]
            left, top = margin + col * cell, margin + row * cell
            if spec.style != Style.SYMBOLS:
                box = (left, top, left + cell - 1, top + cell - 1)
                draw.rectangle(box, fill=thread.rgb)
            if spec.style != Style.COLOR:
                ink = (
                    ink_for(thread.rgb) if spec.style == Style.COLOR_SYMBOLS else BLACK
                )
                center = (left + cell / 2, top + cell / 2)
                draw.text(
                    center, thread.symbol, fill=ink, font=symbol_font, anchor="mm"
                )
    draw_grid_lines(draw, spec, rows, cols)
    draw_numbers(draw, spec, rows, cols)
    return np.asarray(image, dtype=np.uint8).copy()


def draw_grid_lines(
    draw: ImageDraw.ImageDraw, spec: ChartSpec, rows: int, cols: int
) -> None:
    """Draw the thin cell lines and a thick line every bold_every cells."""
    cell, margin = spec.cell_px, spec.margin_px
    right, bottom = margin + cols * cell, margin + rows * cell
    for col in range(cols + 1):
        bold = col % spec.bold_every == 0 or col == cols
        x = margin + col * cell
        draw.line(
            [(x, margin), (x, bottom)],
            fill=BLACK if bold else THIN_LINE,
            width=2 if bold else 1,
        )
    for row in range(rows + 1):
        bold = row % spec.bold_every == 0 or row == rows
        y = margin + row * cell
        draw.line(
            [(margin, y), (right, y)],
            fill=BLACK if bold else THIN_LINE,
            width=2 if bold else 1,
        )


def draw_numbers(
    draw: ImageDraw.ImageDraw, spec: ChartSpec, rows: int, cols: int
) -> None:
    """Write the cell numbers along the top and left margins."""
    cell, margin = spec.cell_px, spec.margin_px
    font = ImageFont.load_default(size=max(8, margin // 4))
    for col in range(spec.bold_every, cols + 1, spec.bold_every):
        position = (margin + col * cell, margin - 6)
        draw.text(position, str(col), fill=BLACK, font=font, anchor="ms")
    for row in range(spec.bold_every, rows + 1, spec.bold_every):
        position = (margin - 6, margin + row * cell)
        draw.text(position, str(row), fill=BLACK, font=font, anchor="rm")


def distort(
    image: RgbImage,
    corners: npt.NDArray[np.float64],
    distortion: Distortion,
    rng: np.random.Generator,
) -> tuple[RgbImage, npt.NDArray[np.float64]]:
    """Degrade a clean chart and follow its grid corners.

    The watermark is printed first, then the page is rotated as on a crooked
    scan, lit unevenly, blurred, given noise and saved as JPEG last.

    Args:
        image: The clean chart.
        corners: Its grid corners.
        distortion: What to do to it.
        rng: Source of randomness.

    Returns:
        The degraded image and the grid corners in it.
    """
    if distortion.watermark:
        image = add_watermark(image, distortion.watermark)
    if distortion.rotation_deg:
        image, corners = rotate(image, corners, distortion.rotation_deg)
    if distortion.lighting:
        image = light_unevenly(image, distortion.lighting, rng)
    if distortion.blur_sigma:
        image = np.asarray(
            cv2.GaussianBlur(image, (0, 0), distortion.blur_sigma), dtype=np.uint8
        )
    if distortion.noise_sigma:
        noise = rng.normal(0.0, distortion.noise_sigma, size=image.shape)
        image = np.clip(image + noise, 0, 255).astype(np.uint8)
    if distortion.jpeg_quality is not None:
        image = jpeg_roundtrip(image, distortion.jpeg_quality)
    return image, corners


def add_watermark(image: RgbImage, text: str) -> RgbImage:
    """Write semi-transparent gray text diagonally across the image."""
    base = Image.fromarray(image).convert("RGBA")
    width, height = base.size
    font = ImageFont.load_default(size=max(12, min(width, height) // 6))
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).text(
        (width / 2, height / 2), text, fill=(120, 120, 120, 90), font=font, anchor="mm"
    )
    layer = layer.rotate(30, resample=Image.Resampling.BICUBIC)
    marked = Image.alpha_composite(base, layer).convert("RGB")
    return np.asarray(marked, dtype=np.uint8).copy()


def rotate(
    image: RgbImage, corners: npt.NDArray[np.float64], degrees: float
) -> tuple[RgbImage, npt.NDArray[np.float64]]:
    """Rotate counterclockwise on a white page large enough to hold it all."""
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), degrees, 1.0)
    cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
    new_width = math.ceil(width * cos + height * sin)
    new_height = math.ceil(width * sin + height * cos)
    matrix[0, 2] += (new_width - width) / 2
    matrix[1, 2] += (new_height - height) / 2
    rotated = cv2.warpAffine(
        image,
        matrix,
        (new_width, new_height),
        flags=cv2.INTER_LINEAR,
        borderValue=WHITE,
    )
    moved = np.hstack([corners, np.ones((4, 1))]) @ matrix.T
    return np.asarray(rotated, dtype=np.uint8), moved.astype(np.float64)


def light_unevenly(
    image: RgbImage, strength: float, rng: np.random.Generator
) -> RgbImage:
    """Darken the image away from a light spot at a random place."""
    height, width = image.shape[:2]
    light_x = float(rng.uniform(0, width))
    light_y = float(rng.uniform(0, height))
    ys, xs = np.mgrid[0:height, 0:width]
    distance = np.hypot(xs - light_x, ys - light_y)
    gain = 1.0 - strength * distance / distance.max()
    lit = image * gain[..., np.newaxis]
    return np.clip(lit, 0, 255).astype(np.uint8)


def jpeg_roundtrip(image: RgbImage, quality: int) -> RgbImage:
    """Save as JPEG in memory and read it back."""
    buffer = io.BytesIO()
    Image.fromarray(image).save(buffer, format="JPEG", quality=quality)
    buffer.seek(0)
    with Image.open(buffer) as decoded:
        return np.asarray(decoded.convert("RGB"), dtype=np.uint8).copy()


def generate(spec: ChartSpec, distortion: Distortion | None = None) -> SyntheticChart:
    """Generate a chart. The same spec and distortion give the same chart.

    Args:
        spec: What to draw. Its seed drives every random choice.
        distortion: How to degrade it, or None for a clean chart.

    Returns:
        The chart with its ground truth.
    """
    distortion = distortion or Distortion()
    rng = np.random.default_rng(spec.seed)
    palette = make_palette(spec.colors, spec.close_colors, rng)
    cells = make_cells(spec.rows, spec.cols, spec.colors, spec.fabric_share, rng)
    image = render(spec, palette, cells)
    image, corners = distort(
        image, grid_corners(spec), distortion, np.random.default_rng([spec.seed, 1])
    )
    return SyntheticChart(
        image=image,
        palette=palette,
        cells=cells,
        corners=corners,
        spec=spec,
        distortion=distortion,
    )
