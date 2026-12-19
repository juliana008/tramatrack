"""Identification of the colors of a chart by grouping alike tones (RF10)."""

from dataclasses import dataclass, replace
from typing import Protocol

import numpy as np
import numpy.typing as npt

from tramatrack.application.chart_import import CellCode, ChartImage, ExactHalf
from tramatrack.domain.colors import (
    CellDoubt,
    ChartColors,
    HalfStitch,
    Rgb,
    Sensitivity,
)
from tramatrack.domain.grid import Grid
from tramatrack.domain.legend import LegendEntry, color_distance

SWATCH_TOLERANCE = 6.0
"""Largest color difference (Delta E) for a legend swatch to be a palette color."""


@dataclass(frozen=True)
class CellSamples:
    """The tone read inside each cell, before any grouping.

    Reading the cells is the slow part, so it is done once per grid and the
    tones are grouped again each time the sensitivity changes.

    Attributes:
        rgb: rows x cols x 3 tones, from 0 to 255.
    """

    rgb: npt.NDArray[np.float64]

    @property
    def rows(self) -> int:
        """Number of rows of cells."""
        return int(self.rgb.shape[0])

    @property
    def cols(self) -> int:
        """Number of columns of cells."""
        return int(self.rgb.shape[1])


class ColorReader(Protocol):
    """Reads the tones of the cells and groups them into colors (ADR 001)."""

    def sample(self, chart: ChartImage, grid: Grid) -> CellSamples:
        """Read the tone inside each cell of the grid.

        Args:
            chart: The chart as pixels.
            grid: Where the cells lie on the chart.

        Returns:
            One tone per cell.
        """
        ...

    def group(self, samples: CellSamples, tolerance: float) -> ChartColors:
        """Group alike tones into colors.

        Args:
            samples: The tone of each cell.
            tolerance: Largest color difference (CIELAB Delta E) of tones
                that may end up as one color.

        Returns:
            The colors, the color of each cell and the cells whose color
            is not sure (RF53).
        """
        ...


@dataclass(frozen=True)
class ColorReading:
    """The colors found on a chart, with what is needed to group them again.

    Attributes:
        samples: The tone of each cell.
        sensitivity: The sensitivity used to group the tones.
        colors: The colors found, most used first.
        exact: True when the colors came from the drawing of a vector file:
            each color of the file is one color, the sensitivity changes
            nothing (RF16) and the only cells in doubt are those whose
            printed code names another color (RF57).
    """

    samples: CellSamples
    sensitivity: Sensitivity
    colors: ChartColors
    exact: bool = False


class IdentifyColors:
    """Use case: find the colors of a chart, with adjustable sensitivity."""

    def __init__(self, reader: ColorReader) -> None:
        """Use a reader for the cells and the grouping.

        Args:
            reader: What reads and groups the tones of the cells.
        """
        self._reader = reader

    def run(
        self, chart: ChartImage, grid: Grid, sensitivity: Sensitivity | None = None
    ) -> ColorReading:
        """Find the colors of a chart whose grid is known.

        The cells of a vector drawing are not read from the pixels: their
        colors come from the file, as long as the grid is still the one read
        from it. Each color of the file is then one color and no cell is in
        doubt, whatever the sensitivity (RF16). The exception is a cell with
        a thread code printed in it (RF57): when the legend gives that code
        another color than the cell has, the cell is in doubt.

        Args:
            chart: The imported chart.
            grid: The confirmed grid of the chart.
            sensitivity: How finely to tell tones apart, or None for the
                default level.

        Returns:
            The colors found, most used first.
        """
        sensitivity = sensitivity or Sensitivity()
        exact = chart.exact
        if exact is not None and exact.grid == grid:
            samples = CellSamples(exact.rgb.astype(np.float64))
            colors = exact_colors(exact.rgb, exact.halves)
            colors = check_printed_codes(colors, exact.codes, chart.legend).by_use()
            return ColorReading(samples, sensitivity, colors, exact=True)
        return self._group(self._reader.sample(chart, grid), sensitivity)

    def regroup(self, reading: ColorReading, sensitivity: Sensitivity) -> ColorReading:
        """Group the same cells again with another sensitivity.

        The cells are not read again, so this is quick enough to follow the
        person while they adjust the sensitivity. Exact colors are not
        grouped, so their reading stays as it is.

        Args:
            reading: An earlier reading of the chart.
            sensitivity: The new sensitivity.

        Returns:
            The colors found with the new sensitivity, most used first.
        """
        if reading.exact or sensitivity == reading.sensitivity:
            return reading
        return self._group(reading.samples, sensitivity)

    def _group(self, samples: CellSamples, sensitivity: Sensitivity) -> ColorReading:
        colors = self._reader.group(samples, sensitivity.tolerance)
        return ColorReading(samples, sensitivity, colors.by_use())


def exact_colors(
    rgb: npt.NDArray[np.uint8], halves: tuple[ExactHalf, ...] = ()
) -> ChartColors:
    """Make each color painted in the cells a color of its own, none in doubt.

    The colors of the half stitches (RF17) join the palette, so a color seen
    only as triangles is a color too.

    Args:
        rgb: rows x cols x 3 colors of the cells, from 0 to 255.
        halves: The half stitches read from the drawing.

    Returns:
        The colors, in no particular order, and the color of each cell.
    """
    rows, cols = int(rgb.shape[0]), int(rgb.shape[1])
    flat = rgb.reshape(-1, 3)
    extra = np.array([half.rgb for half in halves], dtype=np.uint8).reshape(-1, 3)
    palette, found = np.unique(np.vstack([flat, extra]), axis=0, return_inverse=True)
    found = found.reshape(-1)
    colors: tuple[Rgb, ...] = tuple(
        (int(red), int(green), int(blue)) for red, green, blue in palette.tolist()
    )
    indexes = found[: rows * cols].reshape(rows, cols).tolist()
    stitches = tuple(
        HalfStitch(half.row, half.col, int(index))
        for half, index in zip(halves, found[rows * cols :].tolist(), strict=True)
    )
    return ChartColors(
        colors,
        tuple(tuple(int(i) for i in row) for row in indexes),
        halves=stitches,
    )


def check_printed_codes(
    colors: ChartColors,
    codes: tuple[CellCode, ...],
    legend: tuple[LegendEntry, ...],
) -> ChartColors:
    """Put in doubt the cells whose printed code names another color (RF57).

    A text in a cell counts only when it is a code of the legend; any other
    text is a symbol and is left alone. A code the legend gives to two lines,
    or whose swatch matches no color of the chart, says nothing.

    Args:
        colors: The colors found on the chart.
        codes: The text printed inside cells.
        legend: The lines of the legend of the file.

    Returns:
        The colors with a doubt added for each cell whose code points to a
        color other than the one the cell has.
    """
    named: dict[str, set[Rgb]] = {}
    for line in legend:
        named.setdefault(line.code.upper(), set()).add(line.rgb)
    doubts = list(colors.doubts)
    for code in codes:
        swatches = named.get(code.text)
        if swatches is None or len(swatches) != 1 or not colors.palette:
            continue
        distance, index = min(
            (color_distance(next(iter(swatches)), rgb), index)
            for index, rgb in enumerate(colors.palette)
        )
        if distance <= SWATCH_TOLERANCE and index != colors.cells[code.row][code.col]:
            doubts.append(CellDoubt(code.row, code.col, index))
    return replace(colors, doubts=tuple(doubts))
