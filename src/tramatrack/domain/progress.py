"""Which stitches of a chart the person has already done."""

from collections.abc import Iterable

from tramatrack.domain.stitch_chart import StitchChart


class StitchProgress:
    """The stitches marked as done on a chart.

    Fabric cells are never stitches, so they can never be marked.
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

    def can_mark(self, row: int, col: int) -> bool:
        """Tell whether a cell is a stitch that can be marked.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.

        Returns:
            False for fabric and for cells outside the chart.
        """
        grid = self._chart.grid
        if not (0 <= row < grid.rows and 0 <= col < grid.cols):
            return False
        return not self._chart.colors[self._chart.cells[row][col]].fabric

    def is_done(self, row: int, col: int) -> bool:
        """Tell whether a stitch is marked as done.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.

        Returns:
            True when the stitch is done.
        """
        return (row, col) in self._done

    def set_done(self, row: int, col: int, done: bool) -> bool:
        """Mark or unmark one stitch.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.
            done: The new state.

        Returns:
            Whether the state changed; False for fabric or no change.
        """
        if not self.can_mark(row, col) or self.is_done(row, col) == done:
            return False
        self._pending[(row, col)] = done
        if done:
            self._done.add((row, col))
        else:
            self._done.discard((row, col))
        return True

    def toggle(self, row: int, col: int) -> bool | None:
        """Flip one stitch.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.

        Returns:
            The new state, or None when the cell cannot be marked.
        """
        if not self.can_mark(row, col):
            return None
        done = not self.is_done(row, col)
        self.set_done(row, col, done)
        return done
