"""The colors of a chart as the person edits them: names, merges, splits (RF11).

The person can also confirm the color of a cell in doubt (RF53).
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from tramatrack.domain.color_memory import Choices, ColorMemory
from tramatrack.domain.colors import CellDoubt, ChartColors, HalfStitch, Rgb
from tramatrack.domain.equivalents import legend_equivalent
from tramatrack.domain.legend import LegendEntry, color_distance, count_tolerance
from tramatrack.domain.symbols import symbol_for
from tramatrack.domain.threads import (
    ANCHOR,
    DMC,
    Thread,
    find_thread,
    nearest_threads,
)

SIMILAR_DISTANCE = 10.0
"""Color difference (CIELAB Delta E) up to which two colors are suggested as one."""


class InvalidMergeError(ValueError):
    """The colors chosen cannot be merged or split."""


@dataclass(frozen=True)
class DoubtfulCell:
    """A cell whose color is not sure, as the list shows it (RF53).

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        group: Position in the list of the color the app gave the cell.
        other: Position in the list of the color it may be instead. A cell
            the person checked that is no longer in doubt has here the color
            confirmed.
        chosen: Position in the list of the color the cell has now.
        checked: Whether the person confirmed the color of the cell.
    """

    row: int
    col: int
    group: int
    other: int
    chosen: int
    checked: bool = False


@dataclass(frozen=True)
class CellChoice:
    """The color the person confirmed for one cell (RF53).

    Attributes:
        row: Row of the cell, from 0 at the top.
        col: Column of the cell, from 0 at the left.
        source: Index, in the palette found, of the color of the cell.
    """

    row: int
    col: int
    source: int


@dataclass(frozen=True)
class ColorGroup:
    """One color of the list: a color found, or several joined into one.

    Attributes:
        name: Name of the color: the one its thread has in the catalog, "Cor 1"
            and so on without one, or the one the person typed.
        rgb: The color shown. A merged color keeps the one of its first part.
        sources: Indexes, in the palette found, of the colors it stands for.
        count: Number of cells of this color.
        parts: The colors it was made of, empty when it was never merged.
        fabric: Whether it is the fabric, so it is not stitched (RF12).
        symbol: The symbol that marks it, different for each color (RF18).
            A merged color keeps the one of its first part.
        brand: The thread brand read from the legend, empty when unknown (RF13).
        code: The thread code read from the legend, empty when unknown.
            A merged color keeps those of its first part.
        suggested: Whether brand and code are only the app's suggestion, the
            thread of the catalog nearest to the color (RF20).
        legend_brand: The brand the legend gave, when brand and code are the
            thread of the main brand suggested for it (RF40).
        legend_code: The code the legend gave in that case.
        legend_stitches: The stitches the legend gives for it (RF14), None
            when it gives none. A merged color adds up those of its parts.
        half_count: Number of half stitches of this color, apart from count
            (RF17).
        renamed: Whether the person typed the name, so it no longer follows
            the thread.
        choices: What the person decided about it, apart from what the app
            filled in, so it can go on to another sensitivity.
    """

    name: str
    rgb: Rgb
    sources: tuple[int, ...]
    count: int
    parts: tuple["ColorGroup", ...] = ()
    fabric: bool = False
    symbol: str = ""
    brand: str = ""
    code: str = ""
    legend_stitches: int | None = None
    half_count: int = 0
    suggested: bool = False
    legend_brand: str = ""
    legend_code: str = ""
    renamed: bool = False
    choices: Choices = Choices()

    @property
    def merged(self) -> bool:
        """Whether this color was made by joining others."""
        return bool(self.parts)

    def with_choices(self, choices: Choices) -> "ColorGroup":
        """Show what the person decided about the color.

        What the person did not decide stays as it is. The symbol too, as
        only the list knows which ones are free.

        Args:
            choices: What the person decided.

        Returns:
            The color with the choices.
        """
        group = replace(self, choices=choices)
        if choices.name is not None:
            group = replace(group, name=choices.name, renamed=True)
        if choices.thread_chosen:
            thread = choices.thread
            group = replace(
                group,
                name=_thread_name(group, thread),
                brand="" if thread is None else thread.brand,
                code="" if thread is None else thread.code,
                suggested=False,
            )
        if choices.fabric is not None:
            group = replace(group, fabric=choices.fabric)
        return group


@dataclass(frozen=True)
class SimilarPair:
    """Two colors of the list that look almost the same (RF52).

    Attributes:
        first: Position in the list of the first color.
        second: Position in the list of the other color, after the first.
        distance: How different they look (CIELAB Delta E).
    """

    first: int
    second: int
    distance: float


@dataclass(frozen=True)
class CountDifference:
    """A color whose cells found do not match the count of the legend.

    Attributes:
        name: Name of the color.
        brand: The thread brand, empty when unknown.
        code: The thread code, empty when unknown.
        legend: The stitches the legend gives.
        found: The cells found.
    """

    name: str
    brand: str
    code: str
    legend: int
    found: int


@dataclass(frozen=True)
class ColorList:
    """The colors found on a chart, with the edits the person made.

    Every edit returns a new list, so the old one can be kept to undo it.

    Attributes:
        found: The colors as grouped by sensitivity, before any edit.
        groups: The colors to show, in order.
        choices: The colors the person confirmed for single cells, in the
            order they were confirmed.
        memory: What the person decided with earlier sensitivities.
    """

    found: ChartColors
    groups: tuple[ColorGroup, ...]
    choices: tuple[CellChoice, ...] = ()
    memory: ColorMemory = ColorMemory()

    @classmethod
    def of(
        cls,
        found: ChartColors,
        legend: tuple[LegendEntry, ...] = (),
        tolerance: float = 0.0,
    ) -> "ColorList":
        """Start a list with one color for each color found.

        Args:
            found: The colors found on the chart.
            legend: The lines of the legend of the file, if it has one.
                Each fills the brand and code of the color nearest to its
                swatch, if that color is within the tolerance. A line with
                no such color is ignored, and a color already filled keeps
                what the first line gave it (RF13).
            tolerance: Largest color difference (CIELAB Delta E) between a
                swatch and a color for the line to belong to it.

        Returns:
            The list, with names "Cor 1", "Cor 2" and so on, and a symbol
            for each color.
        """
        counts = found.counts
        halves = found.half_counts
        lines = _match_legend(found.palette, legend, tolerance)
        groups = tuple(
            ColorGroup(
                f"Cor {index + 1}",
                rgb,
                (index,),
                counts[index],
                symbol=symbol_for(index),
                brand=lines[index].brand if index in lines else "",
                code=lines[index].code if index in lines else "",
                legend_stitches=lines[index].stitches if index in lines else None,
                half_count=halves[index],
            )
            for index, rgb in enumerate(found.palette)
        )
        return cls(found, groups)

    def with_threads(
        self, threads: Sequence[Thread], others: Sequence[Thread] = ()
    ) -> "ColorList":
        """Link the colors to the threads of the catalog (RF20).

        A color with a code from the legend keeps it, written as the catalog
        writes it when a catalog has that thread. An Anchor or DMC code gives
        way to the thread of the main brand suggested for it (RF40). Every
        other color gets the nearest solid thread, as a suggestion.

        Args:
            threads: The threads of the main brand. None changes nothing.
            others: The threads of the other catalogs, if any.

        Returns:
            The list with the threads filled in.
        """
        if not threads:
            return self
        converted = {ANCHOR.casefold(), DMC.casefold()}
        converted.discard(threads[0].brand.casefold())

        def linked(group: ColorGroup) -> ColorGroup:
            if not group.code:
                nearest = nearest_threads(threads, group.rgb)[0]
                return replace(
                    group,
                    name=_thread_name(group, nearest),
                    brand=nearest.brand,
                    code=nearest.code,
                    suggested=True,
                )
            known = find_thread((*threads, *others), group.brand, group.code)
            if group.brand.casefold() in converted:
                thread = legend_equivalent(
                    group.brand, group.code, group.rgb, threads, others
                )
                if thread is not None:
                    return replace(
                        group,
                        name=_thread_name(group, thread),
                        brand=thread.brand,
                        code=thread.code,
                        suggested=True,
                        legend_brand=group.brand if known is None else known.brand,
                        legend_code=group.code if known is None else known.code,
                    )
            if known is None:
                return group
            return replace(
                group,
                name=_thread_name(group, known),
                brand=known.brand,
                code=known.code,
            )

        return replace(self, groups=tuple(linked(group) for group in self.groups))

    def set_thread(self, index: int, thread: Thread | None) -> "ColorList":
        """Link a color to the thread the person chose, or to none.

        Args:
            index: Position of the color in the list.
            thread: The thread, or None for no thread.

        Returns:
            The list with the thread of that color changed.
        """
        group = self.groups[index]

        def linked(color: ColorGroup) -> ColorGroup:
            return color.with_choices(
                replace(color.choices, thread_chosen=True, thread=thread)
            )

        changed = linked(group)
        # A merged color shows the thread of its first part, so they go together.
        if group.parts:
            parts = (linked(group.parts[0]), *group.parts[1:])
            changed = replace(changed, parts=parts)
        return self._with(index, changed)

    @property
    def chart_colors(self) -> ChartColors:
        """The color of each cell, with the merges and choices applied.

        The cells whose color the person confirmed are no longer in doubt.
        """
        target = self._targets()
        return ChartColors(
            palette=tuple(group.rgb for group in self.groups),
            cells=tuple(
                tuple(target[source] for source in row) for row in self._sources()
            ),
            doubts=tuple(
                CellDoubt(cell.row, cell.col, cell.other)
                for cell in self.doubtful_cells
                if not cell.checked
            ),
            halves=tuple(
                HalfStitch(half.row, half.col, target[half.color])
                for half in self.found.halves
            ),
        )

    @property
    def doubtful_cells(self) -> tuple[DoubtfulCell, ...]:
        """The cells whose color is not sure, with the edits applied (RF53).

        A cell that may be one of two colors stops being in doubt once
        both colors are merged into one. A cell the person checked stays in
        the list, so it can be changed, even when another sensitivity no
        longer doubts it.
        """
        target = self._targets()
        cells = self.found.cells
        chosen = {(choice.row, choice.col): choice.source for choice in self.choices}
        doubtful = []
        for doubt in self.found.doubts:
            group = target[cells[doubt.row][doubt.col]]
            other = target[doubt.other]
            source = chosen.pop((doubt.row, doubt.col), None)
            if group == other and source is None:
                continue
            doubtful.append(
                DoubtfulCell(
                    doubt.row,
                    doubt.col,
                    group,
                    other,
                    chosen=group if source is None else target[source],
                    checked=source is not None,
                )
            )
        if chosen:
            for (row, col), source in chosen.items():
                now = target[source]
                doubtful.append(
                    DoubtfulCell(
                        row, col, target[cells[row][col]], now, now, checked=True
                    )
                )
            doubtful.sort(key=lambda cell: (cell.row, cell.col))
        return tuple(doubtful)

    def choose(self, row: int, col: int, index: int) -> "ColorList":
        """Confirm the color of one cell, which may differ from the one found.

        Only that cell changes. The counts of the colors follow it.

        Args:
            row: Row of the cell, from 0 at the top.
            col: Column of the cell, from 0 at the left.
            index: Position in the list of the color the cell has.

        Returns:
            The list with the color of the cell confirmed.

        Raises:
            IndexError: If the cell is outside the chart or the color is
                outside the list.
        """
        if not (0 <= row < self.found.rows and 0 <= col < self.found.cols):
            msg = f"No cell at row {row}, column {col}"
            raise IndexError(msg)
        if not 0 <= index < len(self.groups):
            msg = f"No color at position {index}"
            raise IndexError(msg)
        # A merged color is known by its first part, which gave its name.
        group = self.groups[index]
        choice = CellChoice(row, col, (group.parts or (group,))[0].sources[0])
        choices = tuple(
            kept for kept in self.choices if (kept.row, kept.col) != (row, col)
        )
        return self.with_cells((*choices, choice))

    def with_cells(self, choices: tuple[CellChoice, ...]) -> "ColorList":
        """Confirm the color of the given cells, and of no other.

        Args:
            choices: The color of each cell confirmed.

        Returns:
            The list with those cells confirmed and the colors counted again.
        """
        updated = replace(self, choices=choices)
        return replace(updated, groups=updated._recounted())

    def accept_doubts(self) -> "ColorList":
        """Confirm every cell still in doubt with the color the app found.

        Cells already checked keep what the person chose.

        Returns:
            The list with all the cells in doubt confirmed.
        """
        pending = [cell for cell in self.doubtful_cells if not cell.checked]
        if not pending:
            return self
        kept = {(choice.row, choice.col): choice for choice in self.choices}
        for cell in pending:
            group = self.groups[cell.group]
            source = (group.parts or (group,))[0].sources[0]
            kept[(cell.row, cell.col)] = CellChoice(cell.row, cell.col, source)
        return self.with_cells(tuple(kept.values()))

    def _sources(self) -> list[list[int]]:
        """The color found of each cell, or the one the person confirmed."""
        sources = [list(row) for row in self.found.cells]
        for choice in self.choices:
            sources[choice.row][choice.col] = choice.source
        return sources

    def _recounted(self) -> tuple[ColorGroup, ...]:
        """The groups and their parts, counting the cells as they are now."""
        per_source = Counter(source for row in self._sources() for source in row)

        def counted(group: ColorGroup) -> ColorGroup:
            return replace(
                group,
                count=sum(per_source[source] for source in group.sources),
                parts=tuple(counted(part) for part in group.parts),
            )

        return tuple(counted(group) for group in self.groups)

    @property
    def count_differences(self) -> tuple[CountDifference, ...]:
        """The colors whose count differs from the one in the legend (RF14).

        A color is listed when the legend gives it a count and the cells found
        differ from it by more than the tolerance. Colors with no count in
        the legend are not checked.
        """
        return tuple(
            CountDifference(
                group.name,
                group.legend_brand or group.brand,
                group.legend_code or group.code,
                legend,
                group.count,
            )
            for group in self._recounted()
            if (legend := group.legend_stitches) is not None
            and abs(group.count - legend) > count_tolerance(legend)
        )

    def similar_pairs(
        self, threshold: float = SIMILAR_DISTANCE
    ) -> tuple[SimilarPair, ...]:
        """Find the pairs of colors that look so alike they may be one thread.

        Fabric colors are left out, as they cannot be merged with thread.

        Args:
            threshold: Largest color difference (CIELAB Delta E) of a pair.

        Returns:
            The pairs, the most alike first.
        """
        pairs = [
            SimilarPair(i, j, distance)
            for i, first in enumerate(self.groups)
            for j, second in enumerate(self.groups)
            if i < j
            and not first.fabric
            and not second.fabric
            and (distance := color_distance(first.rgb, second.rgb)) <= threshold
        ]
        return tuple(sorted(pairs, key=lambda pair: pair.distance))

    @property
    def stitch_groups(self) -> tuple[ColorGroup, ...]:
        """The colors to stitch, which are those not marked as fabric."""
        return tuple(group for group in self.groups if not group.fabric)

    @property
    def stitch_count(self) -> int:
        """Number of cells to stitch, leaving out the fabric."""
        return sum(group.count for group in self.stitch_groups)

    @property
    def half_stitch_count(self) -> int:
        """Number of half stitches to stitch, leaving out the fabric (RF17)."""
        return sum(group.half_count for group in self.stitch_groups)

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
        choices = replace(group.choices, fabric=fabric)
        return self._with(index, group.with_choices(choices))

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
        group = self.groups[index]
        return self._with(index, group.with_choices(replace(group.choices, name=name)))

    def symbols_in_use(self, index: int) -> frozenset[str]:
        """Symbols taken by the other colors, hidden parts included.

        Args:
            index: Position of the color asking, whose own symbol is free.

        Returns:
            The symbols that color cannot take.
        """
        taken = {
            part.symbol
            for position, group in enumerate(self.groups)
            if position != index
            for part in (group, *group.parts)
        }
        taken.update(part.symbol for part in self.groups[index].parts[1:])
        return frozenset(taken)

    def set_symbol(self, index: int, symbol: str) -> "ColorList":
        """Give a color another symbol, different from every other color's.

        Args:
            index: Position of the color in the list.
            symbol: The new symbol, one character or a number.

        Returns:
            The list with the new symbol. The same list if nothing changes.

        Raises:
            ValueError: If the symbol is blank or another color has it.
        """
        symbol = symbol.strip()
        group = self.groups[index]
        if not symbol:
            msg = "A color needs a symbol"
            raise ValueError(msg)
        if symbol == group.symbol:
            return self
        if symbol in self.symbols_in_use(index):
            msg = f"The symbol {symbol} is used by another color"
            raise ValueError(msg)
        # A merged color shows the symbol of its first part, so they go together.

        def marked(color: ColorGroup) -> ColorGroup:
            choices = replace(color.choices, symbol=symbol)
            return replace(color, symbol=symbol, choices=choices)

        changed = marked(group)
        if group.parts:
            parts = (marked(group.parts[0]), *group.parts[1:])
            changed = replace(changed, parts=parts)
        return self._with(index, changed)

    def differing_threads(self, indexes: list[int]) -> tuple[str, ...]:
        """The threads of colors about to be joined, when they are not the same.

        A suggested thread counts like any other, as it is the one the color
        shows. A color with no thread is left out.

        Args:
            indexes: Positions of the colors in the list.

        Returns:
            Each thread once, such as "Anchor 00046", in the order of the
            list. Empty when there are fewer than two different ones.
        """
        threads = dict.fromkeys(
            f"{group.brand} {group.code}".strip()
            for index in sorted(set(indexes))
            if (group := self.groups[index]).code
        )
        return tuple(threads) if len(threads) > 1 else ()

    def merge(self, indexes: list[int], lead: int | None = None) -> "ColorList":
        """Join two or more colors into one.

        One of them gives its name and color. The group takes the place of
        the first of them in the list.

        Args:
            indexes: Positions of the colors in the list.
            lead: Position of the color that gives its name and color, or
                None for the first of them in the list.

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
        if lead in chosen:
            picked.insert(0, picked.pop(chosen.index(lead)))
        first = picked[0]
        parts = tuple(part for group in picked for part in (group.parts or (group,)))
        joined = ColorGroup(
            name=first.name,
            renamed=first.renamed,
            rgb=first.rgb,
            sources=tuple(sorted(s for group in picked for s in group.sources)),
            count=sum(group.count for group in picked),
            half_count=sum(group.half_count for group in picked),
            parts=parts,
            symbol=first.symbol,
            brand=first.brand,
            code=first.code,
            legend_brand=first.legend_brand,
            legend_code=first.legend_code,
            suggested=first.suggested,
            legend_stitches=_legend_total(picked),
            choices=first.choices,
        )
        groups = [
            joined if index == chosen[0] else group
            for index, group in enumerate(self.groups)
            if index == chosen[0] or index not in chosen
        ]
        return replace(self, groups=tuple(groups))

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
        return replace(self, groups=groups)

    def _targets(self) -> dict[int, int]:
        """Position in the list of each color found."""
        return {
            source: index
            for index, group in enumerate(self.groups)
            for source in group.sources
        }

    def _with(self, index: int, group: ColorGroup) -> "ColorList":
        groups = self.groups[:index] + (group,) + self.groups[index + 1 :]
        return replace(self, groups=groups)


def _thread_name(group: ColorGroup, thread: Thread | None) -> str:
    """Return the name a color takes with a thread, unless the person typed one."""
    if group.renamed:
        return group.name
    if thread is not None and thread.color_name:
        return thread.color_name
    first = (group.parts or (group,))[0]
    return f"Cor {first.sources[0] + 1}"


def _match_legend(
    palette: tuple[Rgb, ...], legend: tuple[LegendEntry, ...], tolerance: float
) -> dict[int, LegendEntry]:
    """Give each legend line the color nearest to its swatch, first line first."""
    lines: dict[int, LegendEntry] = {}
    for entry in legend:
        if not palette:
            break
        distance, index = min(
            (color_distance(entry.rgb, rgb), index) for index, rgb in enumerate(palette)
        )
        if distance <= tolerance and index not in lines:
            lines[index] = entry
    return lines


def _legend_total(groups: list[ColorGroup]) -> int | None:
    """Add up the legend counts of the colors that have one."""
    counts = [g.legend_stitches for g in groups if g.legend_stitches is not None]
    return sum(counts) if counts else None
