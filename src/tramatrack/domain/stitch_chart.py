"""A chart as saved in a project: its grid, its colors and the color of each cell.

This is the data the project keeps (ADR 003). The pixels of the original file
are not part of it; the file itself is kept apart (ADR 002).
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import HalfStitch, Rgb
from tramatrack.domain.grid import Grid
from tramatrack.domain.threads import Thread, thread_key


class InvalidStitchChartError(ValueError):
    """The cells, colors or half stitches do not fit the grid of the chart."""


@dataclass(frozen=True)
class ChartColor:
    """One color of a saved chart.

    Attributes:
        name: Name of the color.
        rgb: The color as RGB.
        symbol: The symbol that marks the color.
        brand: Thread brand, empty when unknown.
        code: Thread code, empty when unknown.
        fabric: Whether it is the fabric, so it is not stitched.
        suggested: Whether brand and code are only the app's suggestion, which
            the person has not replaced (RF20).
    """

    name: str
    rgb: Rgb
    symbol: str
    brand: str = ""
    code: str = ""
    fabric: bool = False
    suggested: bool = False


@dataclass(frozen=True)
class StitchChart:
    """What a project keeps of its chart.

    Attributes:
        grid: The grid, in pixels of the original chart image.
        colors: The colors of the chart, in the order of the list.
        cells: For each row, the index in colors of each cell.
        halves: The half stitches, apart from the cells.
    """

    grid: Grid
    colors: tuple[ChartColor, ...]
    cells: tuple[tuple[int, ...], ...]
    halves: tuple[HalfStitch, ...] = ()

    def __post_init__(self) -> None:
        """Check that the cells fill the grid and point to known colors.

        Raises:
            InvalidStitchChartError: If the cells do not make a rows x cols
                table, a cell or half stitch points to a missing color, or a
                half stitch is outside the grid.
        """
        if len(self.cells) != self.grid.rows or any(
            len(row) != self.grid.cols for row in self.cells
        ):
            msg = f"The cells do not fill the {self.grid.cols} x {self.grid.rows} grid"
            raise InvalidStitchChartError(msg)
        known = range(len(self.colors))
        if any(index not in known for row in self.cells for index in row):
            msg = "A cell points to a color that is not in the list"
            raise InvalidStitchChartError(msg)
        for half in self.halves:
            inside = 0 <= half.row < self.grid.rows and 0 <= half.col < self.grid.cols
            if not inside or half.color not in known:
                msg = f"A half stitch does not fit the chart: {half}"
                raise InvalidStitchChartError(msg)

    def with_thread(self, index: int, thread: Thread | None) -> "StitchChart":
        """Link a color to the thread the person chose, or to none (RF20).

        Args:
            index: Position of the color in the list.
            thread: The thread, or None for no thread.

        Returns:
            The chart with that color changed.

        Raises:
            IndexError: If there is no color at that position.
        """
        if not 0 <= index < len(self.colors):
            msg = f"No color at position {index}"
            raise IndexError(msg)
        brand, code = ("", "") if thread is None else (thread.brand, thread.code)
        changed = replace(self.colors[index], brand=brand, code=code, suggested=False)
        colors = (*self.colors[:index], changed, *self.colors[index + 1 :])
        return replace(self, colors=colors)

    def spelled_as(self, threads: Iterable[Thread]) -> "StitchChart":
        """Write the codes as the catalog does, such as "46" for "00046".

        Only the spelling changes, so it is not saved.

        Args:
            threads: The threads of the catalog.

        Returns:
            The chart to show.
        """
        written = {thread_key(item.brand, item.code): item for item in threads}

        def spelled(color: ChartColor) -> ChartColor:
            thread = written.get(thread_key(color.brand, color.code))
            if thread is None or not color.code:
                return color
            return replace(color, brand=thread.brand, code=thread.code)

        return replace(self, colors=tuple(map(spelled, self.colors)))

    @classmethod
    def from_color_list(cls, grid: Grid, colors: ColorList) -> "StitchChart":
        """Build the chart the person confirmed in the import.

        Args:
            grid: The confirmed grid.
            colors: The colors, with the edits the person made.

        Returns:
            The chart, with merges and confirmed cells applied.

        Raises:
            InvalidStitchChartError: If the colors were read from another grid.
        """
        read = colors.chart_colors
        return cls(
            grid=grid,
            colors=tuple(
                ChartColor(
                    name=group.name,
                    rgb=group.rgb,
                    symbol=group.symbol,
                    brand=group.brand,
                    code=group.code,
                    fabric=group.fabric,
                    suggested=group.suggested,
                )
                for group in colors.groups
            ),
            cells=read.cells,
            halves=read.halves,
        )
