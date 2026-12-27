"""What the person decided about the colors, kept by the cells it was for.

Another sensitivity finds other colors, with other places in the palette, so
a decision is remembered with the cells of the color it was made for. The
cells are the same whatever the sensitivity.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from tramatrack.domain.threads import Thread

Cells = frozenset[tuple[int, int]]
"""Cells of a color, as row and column."""


@dataclass(frozen=True)
class Choices:
    """What the person decided about one color. The rest is the app's.

    Attributes:
        name: The name typed, None when the person typed none.
        thread_chosen: Whether the person picked the thread, or picked none.
        thread: The thread picked, None for no thread.
        symbol: The symbol picked, None when the person picked none.
        fabric: Whether the person marked the color as fabric or took the
            mark off, None when they did neither.
    """

    name: str | None = None
    thread_chosen: bool = False
    thread: Thread | None = None
    symbol: str | None = None
    fabric: bool | None = None

    def over(self, other: "Choices") -> "Choices":
        """Put these choices over others, which stay where this has none.

        Args:
            other: The choices below.

        Returns:
            The choices put together.
        """
        by = self if self.thread_chosen else other
        return Choices(
            name=other.name if self.name is None else self.name,
            thread_chosen=by.thread_chosen,
            thread=by.thread,
            symbol=other.symbol if self.symbol is None else self.symbol,
            fabric=other.fabric if self.fabric is None else self.fabric,
        )


@dataclass(frozen=True)
class RememberedColor:
    """The choices made for a color, or for several joined by the person.

    Attributes:
        parts: The cells of the color. A joined color has those of each of
            its parts, the one that gives name and color first.
        choices: What the person decided about it.
    """

    parts: tuple[Cells, ...]
    choices: Choices


@dataclass(frozen=True)
class RememberedCell:
    """The color the person confirmed for one cell (RF53).

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        color: The cells of the color confirmed.
    """

    row: int
    col: int
    color: Cells


@dataclass(frozen=True)
class ShownColor:
    """The choices a grouping started with, to tell later what was edited.

    Attributes:
        sources: Indexes, in the palette found, of the colors it stands for.
        choices: The choices it started with.
        origin: Position in the memory of the color they came from, None
            when they came from none.
        links: Positions in the memory of the joins that made it.
    """

    sources: frozenset[int]
    choices: Choices
    origin: int | None = None
    links: tuple[int, ...] = ()


@dataclass(frozen=True)
class ColorMemory:
    """The decisions made with every sensitivity so far.

    Attributes:
        colors: The colors decided about, the latest decision last.
        cells: The cells whose color was confirmed.
        shown: How the current grouping started, for the colors found.
        joined: How it started, for the colors joined by the person.
        shown_cells: The color found, by index in the palette, each cell
            confirmed started with, in the order of cells.
    """

    colors: tuple[RememberedColor, ...] = ()
    cells: tuple[RememberedCell, ...] = ()
    shown: tuple[ShownColor, ...] = ()
    joined: tuple[ShownColor, ...] = ()
    shown_cells: tuple[int, ...] = ()


def shared_cells(
    cells: Iterable[tuple[int, int]], found: Sequence[Sequence[int]]
) -> Counter[int]:
    """Count how many of the cells each color of a grouping has.

    Args:
        cells: The cells to look up, as row and column.
        found: For each row, the index in the palette of each cell.

    Returns:
        The number of cells of each color that has any.
    """
    return Counter(found[row][col] for row, col in cells)


def main_color(cells: Iterable[tuple[int, int]], found: Sequence[Sequence[int]]) -> int:
    """Find the color of a grouping that has most of the cells.

    Args:
        cells: The cells to look up, at least one.
        found: For each row, the index in the palette of each cell.

    Returns:
        The index of the color, the first one when several have as many.
    """
    shared = shared_cells(cells, found)
    return min(shared, key=lambda index: (-shared[index], index))
