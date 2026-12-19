"""The colors of a chart and how alike two tones may be to count as one (RF10).

The reader also notes the cells whose color it is not sure of (RF53).
"""

from collections import Counter
from dataclasses import dataclass, replace

Rgb = tuple[int, int, int]
"""A color as red, green and blue, each from 0 to 255."""

MIN_SENSITIVITY = 1
"""Least sensitive level: only clearly different tones are told apart."""
MAX_SENSITIVITY = 10
"""Most sensitive level: even near shades count as separate colors."""
DEFAULT_SENSITIVITY = 5
"""Level used until the person chooses another one."""
MAX_TOLERANCE = 30.0
"""Color difference (CIELAB Delta E) still grouped at the least sensitive level."""
MIN_TOLERANCE = 3.0
"""Color difference (CIELAB Delta E) still grouped at the most sensitive level."""


class InvalidSensitivityError(ValueError):
    """The sensitivity level is outside the allowed range."""


class InvalidColorsError(ValueError):
    """The colors of a chart do not match its cells."""


@dataclass(frozen=True)
class Sensitivity:
    """How finely the tones of a chart are told apart.

    A higher level finds more colors, since tones must be closer to be
    grouped. A lower level groups more tones together, which helps with
    faded scans and photos.

    Attributes:
        level: From MIN_SENSITIVITY to MAX_SENSITIVITY.
    """

    level: int = DEFAULT_SENSITIVITY

    def __post_init__(self) -> None:
        """Check the level.

        Raises:
            InvalidSensitivityError: If the level is out of range.
        """
        if not MIN_SENSITIVITY <= self.level <= MAX_SENSITIVITY:
            msg = (
                f"Sensitivity must be from {MIN_SENSITIVITY} to {MAX_SENSITIVITY},"
                f" got {self.level}"
            )
            raise InvalidSensitivityError(msg)

    @property
    def tolerance(self) -> float:
        """Largest color difference (CIELAB Delta E) of tones grouped as one.

        The tolerance shrinks by the same factor at each level, from
        MAX_TOLERANCE at the least sensitive level to MIN_TOLERANCE at the
        most sensitive one, so each step changes the result about as much.
        """
        share = (self.level - MIN_SENSITIVITY) / (MAX_SENSITIVITY - MIN_SENSITIVITY)
        return float(MAX_TOLERANCE * (MIN_TOLERANCE / MAX_TOLERANCE) ** share)


@dataclass(frozen=True)
class CellDoubt:
    """A cell whose color the reader is not sure of (RF53).

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        other: Index in the palette of the color the cell may be instead.
    """

    row: int
    col: int
    other: int


@dataclass(frozen=True)
class HalfStitch:
    """A half stitch: a triangle that fills half of a cell (RF17).

    A cell may hold two of them, each in its own color.

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        color: Index in the palette of the color of the half stitch.
    """

    row: int
    col: int
    color: int


@dataclass(frozen=True)
class ChartColors:
    """The colors found on a chart and the color of each of its cells.

    Attributes:
        palette: The colors found, as RGB.
        cells: For each row, the index in palette of the color of each cell.
        doubts: The cells whose color the reader is not sure of, from the
            top left, row by row.
        halves: The half stitches found, counted apart from the cells (RF17).
    """

    palette: tuple[Rgb, ...]
    cells: tuple[tuple[int, ...], ...]
    doubts: tuple[CellDoubt, ...] = ()
    halves: tuple[HalfStitch, ...] = ()

    def __post_init__(self) -> None:
        """Check that the cells form a grid and point to palette colors.

        Raises:
            InvalidColorsError: If there are no cells, the rows differ in
                length, a cell points outside the palette, a color is not
                a valid RGB value, or a doubt is outside the grid or points
                to the color the cell already has.
        """
        if not self.cells or not self.cells[0]:
            msg = "A chart needs cells"
            raise InvalidColorsError(msg)
        cols = len(self.cells[0])
        if any(len(row) != cols for row in self.cells):
            msg = "Every row of cells must have the same length"
            raise InvalidColorsError(msg)
        count = len(self.palette)
        if any(not 0 <= index < count for row in self.cells for index in row):
            msg = "A cell points to a color outside the palette"
            raise InvalidColorsError(msg)
        for rgb in self.palette:
            if len(rgb) != 3 or any(not 0 <= value <= 255 for value in rgb):
                msg = f"Not an RGB color: {rgb}"
                raise InvalidColorsError(msg)
        for doubt in self.doubts:
            if not (0 <= doubt.row < len(self.cells) and 0 <= doubt.col < cols):
                msg = f"A doubt is outside the grid: {doubt}"
                raise InvalidColorsError(msg)
            if not 0 <= doubt.other < count:
                msg = f"A doubt points to a color outside the palette: {doubt}"
                raise InvalidColorsError(msg)
            if doubt.other == self.cells[doubt.row][doubt.col]:
                msg = f"A doubt points to the color the cell already has: {doubt}"
                raise InvalidColorsError(msg)

        for half in self.halves:
            if not (0 <= half.row < len(self.cells) and 0 <= half.col < cols):
                msg = f"A half stitch is outside the grid: {half}"
                raise InvalidColorsError(msg)
            if not 0 <= half.color < count:
                msg = f"A half stitch has a color outside the palette: {half}"
                raise InvalidColorsError(msg)

    @property
    def rows(self) -> int:
        """Number of rows of cells."""
        return len(self.cells)

    @property
    def cols(self) -> int:
        """Number of columns of cells."""
        return len(self.cells[0])

    @property
    def counts(self) -> tuple[int, ...]:
        """Number of cells of each palette color, in palette order."""
        found = Counter(index for row in self.cells for index in row)
        return tuple(found[index] for index in range(len(self.palette)))

    @property
    def half_counts(self) -> tuple[int, ...]:
        """Number of half stitches of each palette color, in palette order."""
        found = Counter(half.color for half in self.halves)
        return tuple(found[index] for index in range(len(self.palette)))

    def color_of(self, row: int, col: int) -> Rgb:
        """Return the color of a cell.

        Args:
            row: Row of the cell, from 0 at the top.
            col: Column of the cell, from 0 at the left.

        Returns:
            The color of the cell.
        """
        return self.palette[self.cells[row][col]]

    def by_use(self) -> "ChartColors":
        """Return the same colors, most used first and unused ones dropped.

        Colors used by as many cells keep their order. A color used only by
        half stitches is kept, after the others. A doubt about a color that
        is dropped goes with it.

        Returns:
            The colors in the new order, with the cells and doubts pointing
            to them.
        """
        counts = self.counts
        halves = self.half_counts
        order = sorted(
            (index for index, count in enumerate(counts) if count or halves[index]),
            key=lambda index: -counts[index],
        )
        new_index = {old: new for new, old in enumerate(order)}
        return ChartColors(
            palette=tuple(self.palette[old] for old in order),
            cells=tuple(tuple(new_index[index] for index in row) for row in self.cells),
            doubts=tuple(
                replace(doubt, other=new_index[doubt.other])
                for doubt in self.doubts
                if doubt.other in new_index
            ),
            halves=tuple(
                replace(half, color=new_index[half.color]) for half in self.halves
            ),
        )
