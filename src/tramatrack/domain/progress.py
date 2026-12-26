"""Which stitches of a chart the person has already done."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from tramatrack.domain.stitch_chart import StitchChart


@dataclass(frozen=True)
class StitchCount:
    """How many stitches of a color, or of the whole chart, are done.

    Attributes:
        done: Stitches done.
        total: Stitches in all.
    """

    done: int
    total: int

    @property
    def missing(self) -> int:
        """Stitches still to do."""
        return self.total - self.done

    @property
    def percent(self) -> int:
        """Whole percent done, rounded down so 100 means really finished."""
        return self.done * 100 // self.total if self.total else 0


Step = dict[tuple[int, int], bool]
"""One step of the history: each stitch it changed, with its state before."""


class StitchProgress:
    """The stitches marked as done on a chart, with undo and redo (RF47).

    Fabric cells are never stitches, so they can never be marked.

    Every change is a step of the history. A change made between
    :meth:`begin_step` and :meth:`end_step`, such as a whole drag, is one
    step; :meth:`set_area` is one step on its own. The history lives only
    while the chart is open.
    """

    def __init__(
        self, chart: StitchChart, done: Iterable[tuple[int, int]] = ()
    ) -> None:
        """Start with the given stitches done, all of them already saved.

        Args:
            chart: The chart being stitched.
            done: Stitches done before, as (row, col) pairs counted from 0.
                Cells that cannot be marked are ignored.
        """
        self._chart = chart
        self._done: set[tuple[int, int]] = {
            (row, col) for row, col in done if self.can_mark(row, col)
        }
        self._pending: dict[tuple[int, int], bool] = {}
        self._totals: Counter[int] = Counter()
        for row_cells in chart.cells:
            self._totals.update(
                index for index in row_cells if not chart.colors[index].fabric
            )
        self._done_by_color: Counter[int] = Counter(
            self._color_of(*cell) for cell in self._done
        )
        self._undo: list[Step] = []
        self._redo: list[Step] = []
        self._step: Step | None = None

    def _color_of(self, row: int, col: int) -> int:
        return self._chart.cells[row][col]

    def count_of_color(self, color: int) -> StitchCount:
        """Count the stitches of one color of the chart.

        Args:
            color: Index of the color in the chart colors.

        Returns:
            Stitches done and in all; zero for the fabric.
        """
        return StitchCount(self._done_by_color[color], self._totals[color])

    def done_by_color(self) -> dict[int, int]:
        """Return how many stitches of each color index are done."""
        return dict(self._done_by_color)

    def count_all(self) -> StitchCount:
        """Count the stitches of the whole chart.

        Returns:
            Stitches done and in all, without the fabric.
        """
        return StitchCount(len(self._done), self._totals.total())

    def pending_changes(
        self,
    ) -> tuple[frozenset[tuple[int, int]], frozenset[tuple[int, int]]]:
        """Return what changed since the last save.

        Returns:
            The stitches marked and the stitches unmarked, as (row, col) pairs.
        """
        marked = frozenset(cell for cell, done in self._pending.items() if done)
        unmarked = frozenset(cell for cell, done in self._pending.items() if not done)
        return marked, unmarked

    def mark_saved(self) -> None:
        """Forget the pending changes, once they are safely saved."""
        self._pending.clear()

    @property
    def done_count(self) -> int:
        """Number of stitches done."""
        return len(self._done)

    def done_cells(self) -> frozenset[tuple[int, int]]:
        """Return the stitches done, as (row, col) pairs counted from 0."""
        return frozenset(self._done)

    def can_mark(self, row: int, col: int, color: int | None = None) -> bool:
        """Tell whether a cell is a stitch that can be marked.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.
            color: Index of the only color that can change; None for all colors.

        Returns:
            False for fabric, for cells outside the chart and for stitches of
            another color.
        """
        grid = self._chart.grid
        if not (0 <= row < grid.rows and 0 <= col < grid.cols):
            return False
        index = self._chart.cells[row][col]
        if color is not None and index != color:
            return False
        return not self._chart.colors[index].fabric

    def is_done(self, row: int, col: int) -> bool:
        """Tell whether a stitch is marked as done.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.

        Returns:
            True when the stitch is done.
        """
        return (row, col) in self._done

    def set_done(
        self, row: int, col: int, done: bool, color: int | None = None
    ) -> bool:
        """Mark or unmark one stitch; outside an open step it is a step of its own.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.
            done: The new state.
            color: Index of the only color that can change; None for all colors.

        Returns:
            Whether the state changed; False for fabric, another color or no
            change.
        """
        if not self.can_mark(row, col, color) or self.is_done(row, col) == done:
            return False
        self._redo.clear()
        if self._step is None:
            self._undo.append({(row, col): not done})
        else:
            self._step.setdefault((row, col), not done)
        self._apply(row, col, done)
        return True

    def _apply(self, row: int, col: int, done: bool) -> None:
        """Change one stitch that can be marked, without touching the history."""
        if self.is_done(row, col) == done:
            return
        self._pending[(row, col)] = done
        self._done_by_color[self._color_of(row, col)] += 1 if done else -1
        if done:
            self._done.add((row, col))
        else:
            self._done.discard((row, col))

    def begin_step(self) -> None:
        """Gather the next changes in one step, until :meth:`end_step`.

        A step still open is closed first.
        """
        self.end_step()
        self._step = {}

    def end_step(self) -> None:
        """Close the open step; a step that changed nothing is dropped."""
        step, self._step = self._step, None
        if not step:
            return
        changed = {
            cell: before
            for cell, before in step.items()
            if self.is_done(*cell) != before
        }
        if changed:
            self._undo.append(changed)

    @property
    def can_undo(self) -> bool:
        """Whether there is a step to undo."""
        return bool(self._undo or self._step)

    @property
    def can_redo(self) -> bool:
        """Whether there is an undone step to redo."""
        return bool(self._redo)

    def undo(self) -> list[tuple[int, int]]:
        """Undo the last step, closing the open one first.

        Returns:
            The stitches that changed; empty when there is nothing to undo.
        """
        self.end_step()
        if not self._undo:
            return []
        step = self._undo.pop()
        for (row, col), before in step.items():
            self._apply(row, col, before)
        self._redo.append(step)
        return list(step)

    def redo(self) -> list[tuple[int, int]]:
        """Redo the last undone step.

        Returns:
            The stitches that changed; empty when there is nothing to redo.
        """
        self.end_step()
        if not self._redo:
            return []
        step = self._redo.pop()
        for (row, col), before in step.items():
            self._apply(row, col, not before)
        self._undo.append(step)
        return list(step)

    def next_missing(
        self, after: tuple[int, int] | None = None, color: int | None = None
    ) -> tuple[int, int] | None:
        """Find the next stitch to do, in reading order (RF27).

        The search goes on from the start of the chart after its last cell.

        Args:
            after: Row and column to start after; None starts at the top left.
            color: Index of the only color to look for; None for all colors.

        Returns:
            Row and column of the stitch, or None when none is missing.
        """
        grid = self._chart.grid
        total = grid.rows * grid.cols
        start = -1 if after is None else after[0] * grid.cols + after[1]
        for step in range(1, total + 1):
            row, col = divmod((start + step) % total, grid.cols)
            if self.can_mark(row, col, color) and not self.is_done(row, col):
                return row, col
        return None

    def area_changes(
        self,
        top_left: tuple[int, int],
        bottom_right: tuple[int, int],
        done: bool,
        color: int | None = None,
    ) -> list[tuple[int, int]]:
        """List the stitches of an area that marking or unmarking would change.

        Args:
            top_left: Row and column of one corner, counted from 0, inclusive.
            bottom_right: Row and column of the opposite corner, inclusive.
            done: The state the stitches would get.
            color: Index of the only color to change; None for all colors.

        Returns:
            The (row, col) pairs that are stitches of the wanted color and not
            in the wanted state yet. Fabric is never listed.
        """
        grid = self._chart.grid
        rows = range(max(top_left[0], 0), min(bottom_right[0], grid.rows - 1) + 1)
        cols = range(max(top_left[1], 0), min(bottom_right[1], grid.cols - 1) + 1)
        return [
            (row, col)
            for row in rows
            for col in cols
            if self.can_mark(row, col, color) and self.is_done(row, col) != done
        ]

    def set_area(
        self,
        top_left: tuple[int, int],
        bottom_right: tuple[int, int],
        done: bool,
        color: int | None = None,
    ) -> list[tuple[int, int]]:
        """Mark or unmark the stitches of an area, as one step.

        Args:
            top_left: Row and column of one corner, counted from 0, inclusive.
            bottom_right: Row and column of the opposite corner, inclusive.
            done: The new state.
            color: Index of the only color to change; None for all colors.

        Returns:
            The stitches that changed.
        """
        changed = self.area_changes(top_left, bottom_right, done, color)
        own_step = self._step is None
        if own_step:
            self.begin_step()
        for row, col in changed:
            self.set_done(row, col, done)
        if own_step:
            self.end_step()
        return changed

    def toggle(self, row: int, col: int, color: int | None = None) -> bool | None:
        """Flip one stitch.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.
            color: Index of the only color that can change; None for all colors.

        Returns:
            The new state, or None when the cell cannot be marked.
        """
        if not self.can_mark(row, col, color):
            return None
        done = not self.is_done(row, col)
        self.set_done(row, col, done)
        return done
