"""The legend of a chart: which thread line each color stands for (RF13)."""

from dataclasses import dataclass
from functools import lru_cache

from tramatrack.domain.colors import Rgb


@dataclass(frozen=True)
class LegendEntry:
    """One line of a legend: a swatch and the thread it names.

    Attributes:
        rgb: The color of the swatch printed beside the line.
        brand: The thread brand, for example "DMC" or "Anchor".
        code: The code of the thread in that brand, for example "310".
        stitches: The number of stitches the legend gives for this line
            (RF14), or None when the line has no count.
    """

    rgb: Rgb
    brand: str
    code: str
    stitches: int | None = None


def count_tolerance(legend_count: int) -> float:
    """Tell how far a found count may lie from the legend's before it is a gap.

    Args:
        legend_count: The number of stitches the legend gives.

    Returns:
        The larger of 2% of the legend count and 3 stitches (RF14).
    """
    return max(0.02 * legend_count, 3.0)


def color_distance(first: Rgb, second: Rgb) -> float:
    """Tell how different two colors look (CIELAB Delta E, 1976).

    Args:
        first: One color.
        second: The other color.

    Returns:
        0 for the same color; larger for colors further apart.
    """
    one, other = _to_lab(first), _to_lab(second)
    return float(sum((a - b) ** 2 for a, b in zip(one, other, strict=True)) ** 0.5)


@lru_cache(maxsize=4096)
def _to_lab(rgb: Rgb) -> tuple[float, float, float]:
    """Convert an sRGB color to CIELAB (D65)."""

    def linear(value: int) -> float:
        channel = value / 255
        if channel <= 0.04045:
            return channel / 12.92
        return float(((channel + 0.055) / 1.055) ** 2.4)

    red, green, blue = (linear(value) for value in rgb)
    x = (0.4124 * red + 0.3576 * green + 0.1805 * blue) / 0.95047
    y = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    z = (0.0193 * red + 0.1192 * green + 0.9505 * blue) / 1.08883

    def bend(value: float) -> float:
        if value > 216 / 24389:
            return float(value ** (1 / 3))
        return (24389 / 27 * value + 16) / 116

    fx, fy, fz = bend(x), bend(y), bend(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)
