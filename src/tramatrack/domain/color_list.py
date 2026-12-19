"""The colors of a chart as the person edits them: names, merges, splits (RF11)."""

from dataclasses import dataclass, replace

from tramatrack.domain.colors import CellDoubt, ChartColors, Rgb


class InvalidMergeError(ValueError):
    """The colors chosen cannot be merged or split."""


@dataclass(frozen=True)
class DoubtfulCell:
    """A cell whose color is not sure, as the list shows it (RF53).

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        group: Position in the list of the color the cell was given.
        other: Position in the list of the color it may be instead.
    """

    row: int
    col: int
    group: int
    other: int


@dataclass(frozen=True)
class ColorGroup:
    """One color of the list: a color found, or several joined into one.

    Attributes:
        name: Name given to the color.
        rgb: The color shown. A merged color keeps the one of its first part.
        sources: Indexes, in the palette found, of the colors it stands for.
        count: Number of cells of this color.
        parts: The colors it was made of, empty when it was never merged.
        fabric: Whether it is the fabric, so it is not stitched (RF12).
    """

    name: str
    rgb: Rgb
    sources: tuple[int, ...]
    count: int
    parts: tuple["ColorGroup", ...] = ()
    fabric: bool = False

    @property
    def merged(self) -> bool:
        """Whether this color was made by joining others."""
        return bool(self.parts)


@dataclass(frozen=True)
class ColorList:
    """The colors found on a chart, with the edits the person made.

    Every edit returns a new list, so the old one can be kept to undo it.

    Attributes:
        found: The colors as grouped by sensitivity, before any edit.
        groups: The colors to show, in order.
    """

    found: ChartColors
    groups: tuple[ColorGroup, ...]

    @classmethod
    def of(cls, found: ChartColors) -> "ColorList":
        """Start a list with one color for each color found.

        Args:
            found: The colors found on the chart.

        Returns:
            The list, with names "Cor 1", "Cor 2" and so on.
        """
        counts = found.counts
        groups = tuple(
            ColorGroup(f"Cor {index + 1}", rgb, (index,), counts[index])
            for index, rgb in enumerate(found.palette)
        )
        return cls(found, groups)

    @property
    def chart_colors(self) -> ChartColors:
        """The colors and the color of each cell, with the merges applied."""
        target = self._targets()
        return ChartColors(
            palette=tuple(group.rgb for group in self.groups),
            cells=tuple(tuple(target[i] for i in row) for row in self.found.cells),
            doubts=tuple(
                CellDoubt(cell.row, cell.col, cell.other)
                for cell in self.doubtful_cells
            ),
        )

    @property
    def doubtful_cells(self) -> tuple[DoubtfulCell, ...]:
        """The cells whose color is not sure, with the merges applied (RF53).

        A cell that may be one of two colors stops being in doubt once
        both colors are merged into one.
        """
        target = self._targets()
        cells = self.found.cells
        doubtful = (
            DoubtfulCell(
                doubt.row,
                doubt.col,
                target[cells[doubt.row][doubt.col]],
                target[doubt.other],
            )
            for doubt in self.found.doubts
        )
        return tuple(cell for cell in doubtful if cell.group != cell.other)

    @property
    def stitch_groups(self) -> tuple[ColorGroup, ...]:
        """The colors to stitch, which are those not marked as fabric."""
        return tuple(group for group in self.groups if not group.fabric)

    @property
    def stitch_count(self) -> int:
        """Number of cells to stitch, leaving out the fabric."""
        return sum(group.count for group in self.stitch_groups)

    def set_fabric(self, index: int, fabric: bool) -> "ColorList":
        """Mark a color as fabric, or take the mark off.

        Args:
            index: Position of the color in the list.
            fabric: Whether the color is the fabric.

        Returns:
            The list with the color marked or unmarked.
        """
        group = self.groups[index]
        if group.fabric == fabric:
            return self
        return self._with(index, replace(group, fabric=fabric))

    def rename(self, index: int, name: str) -> "ColorList":
        """Give a color another name.

        Args:
            index: Position of the color in the list.
            name: The new name. A blank one keeps the old name.

        Returns:
            The list with the new name.
        """
        name = name.strip()
        if not name or name == self.groups[index].name:
            return self
        return self._with(index, replace(self.groups[index], name=name))

    def merge(self, indexes: list[int]) -> "ColorList":
        """Join two or more colors into one.

        The first of them in the list gives its name and color, and takes
        the place of the group.

        Args:
            indexes: Positions of the colors in the list.

        Returns:
            The list with those colors joined.

        Raises:
            InvalidMergeError: If fewer than two colors are given, one is
                out of the list, or one is marked as fabric.
        """
        chosen = sorted(set(indexes))
        if len(chosen) < 2 or chosen[0] < 0 or chosen[-1] >= len(self.groups):
            msg = "Pick two or more colors of the list to merge"
            raise InvalidMergeError(msg)
        picked = [self.groups[index] for index in chosen]
        if any(group.fabric for group in picked):
            msg = "A fabric color cannot be merged with thread colors"
            raise InvalidMergeError(msg)
        first = picked[0]
        parts = tuple(part for group in picked for part in (group.parts or (group,)))
        joined = ColorGroup(
            name=first.name,
            rgb=first.rgb,
            sources=tuple(sorted(s for group in picked for s in group.sources)),
            count=sum(group.count for group in picked),
            parts=parts,
        )
        groups = [
            joined if index == chosen[0] else group
            for index, group in enumerate(self.groups)
            if index == chosen[0] or index not in chosen
        ]
        return ColorList(self.found, tuple(groups))

    def split(self, index: int) -> "ColorList":
        """Give a merged color back as the colors it was made of.

        Args:
            index: Position of the merged color in the list.

        Returns:
            The list with the original colors in its place.

        Raises:
            InvalidMergeError: If the color was never merged.
        """
        group = self.groups[index]
        if not group.merged:
            msg = "Only a merged color can be split"
            raise InvalidMergeError(msg)
        groups = self.groups[:index] + group.parts + self.groups[index + 1 :]
        return ColorList(self.found, groups)

    def _targets(self) -> dict[int, int]:
        """Position in the list of each color found."""
        return {
            source: index
            for index, group in enumerate(self.groups)
            for source in group.sources
        }

    def _with(self, index: int, group: ColorGroup) -> "ColorList":
        groups = self.groups[:index] + (group,) + self.groups[index + 1 :]
        return ColorList(self.found, groups)
