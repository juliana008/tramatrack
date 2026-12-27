"""Carry the choices of the person over to another sensitivity (RF10, RF11).

Each decision goes to the color that has most of the cells it was made for:

- When the new grouping joins colors with choices, the color shows those of
  the one with more cells. The others stay in the memory, so they come back
  with the sensitivity that tells the colors apart.
- When it splits a color with choices, the larger tone keeps them and the
  others are new colors.
- Colors joined by the person stay joined, and cells already checked stay
  checked.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from tramatrack.domain.color_list import CellChoice, ColorGroup, ColorList
from tramatrack.domain.color_memory import (
    Cells,
    Choices,
    ColorMemory,
    RememberedCell,
    RememberedColor,
    ShownColor,
    main_color,
    shared_cells,
)
from tramatrack.domain.symbols import symbol_for


def carry_choices(before: ColorList, fresh: ColorList) -> ColorList:
    """Apply what the person decided to a new grouping of the same cells.

    Args:
        before: The list the person edited, with what it remembers of
            earlier sensitivities.
        fresh: The list of the new grouping, with no edits.

    Returns:
        The new list with the choices, joins and checked cells.

    Raises:
        ValueError: If the lists are of charts of different sizes.
    """
    size = (before.found.rows, before.found.cols)
    if size != (fresh.found.rows, fresh.found.cols):
        msg = "The choices belong to a chart of another size"
        raise ValueError(msg)
    return _recall(_remember(before), fresh)


def _cells_by_color(colors: ColorList) -> list[Cells]:
    """The cells of each color found."""
    cells: list[set[tuple[int, int]]] = [set() for _ in colors.found.palette]
    for row, line in enumerate(colors.found.cells):
        for col, source in enumerate(line):
            cells[source].add((row, col))
    return [frozenset(members) for members in cells]


def _union(parts: tuple[Cells, ...]) -> Cells:
    """All the cells of the parts of a color."""
    return frozenset(cell for part in parts for cell in part)


class _Colors:
    """The remembered colors while the edits of a list are added to them."""

    def __init__(self, colors: tuple[RememberedColor, ...]) -> None:
        self._entries: list[RememberedColor | None] = list(colors)
        self._moved: dict[int, int] = {}

    def decide(self, shown: ShownColor, parts: tuple[Cells, ...], new: Choices) -> None:
        """Keep an edit made to a color.

        It replaces the choices the color was showing when they were made for
        most of its cells. Otherwise they belong to a smaller color that is
        only hidden in this one, so they are left for when it comes back.
        """
        entry = None if shown.origin is None else self._entry(shown.origin)
        if shown.origin is not None and entry is not None:
            cells = _union(parts)
            if 2 * len(cells & _union(entry.parts)) > len(cells):
                self.drop(shown.origin)
                self._moved[shown.origin] = len(self._entries)
                self._entries.append(replace(entry, choices=new))
                return
        self.add(parts, new)

    def add(self, parts: tuple[Cells, ...], choices: Choices) -> None:
        self._entries.append(RememberedColor(parts, choices))

    def _entry(self, index: int) -> RememberedColor | None:
        return self._entries[self._moved.get(index, index)]

    def drop(self, index: int) -> None:
        self._entries[self._moved.get(index, index)] = None

    def kept(self) -> tuple[RememberedColor, ...]:
        return tuple(entry for entry in self._entries if entry is not None)


def _remember(before: ColorList) -> ColorMemory:
    """Add to the memory what changed since the grouping was shown."""
    memory = before.memory
    cells = _cells_by_color(before)
    colors = _Colors(memory.colors)
    shown = {color.sources: color for color in memory.shown}
    for part in (part for group in before.groups for part in group.parts or (group,)):
        sources = frozenset(part.sources)
        start = shown.get(sources, ShownColor(sources, Choices()))
        if part.choices != start.choices and cells[part.sources[0]]:
            colors.decide(start, (cells[part.sources[0]],), part.choices)

    joined = {color.sources: color for color in memory.joined}
    merged = {frozenset(g.sources): g for g in before.groups if g.merged}
    for sources, color in joined.items():
        # A join inside a larger one still holds; any other was undone.
        if not any(sources <= other for other in merged):
            for link in color.links:
                colors.drop(link)
    for sources, group in merged.items():
        parts = tuple(
            cells[part.sources[0]] for part in group.parts if cells[part.sources[0]]
        )
        known = joined.get(sources)
        if known is None:
            colors.add(parts, group.choices)
        elif group.choices != known.choices:
            colors.decide(known, parts, group.choices)

    started = {
        (cell.row, cell.col): (cell, source)
        for cell, source in zip(memory.cells, memory.shown_cells, strict=True)
    }
    checked = []
    for choice in before.choices:
        cell, source = started.get((choice.row, choice.col), (None, None))
        if cell is None or source != choice.source:
            cell = RememberedCell(choice.row, choice.col, cells[choice.source])
        if cell.color:
            checked.append(cell)
    return ColorMemory(colors.kept(), tuple(checked))


@dataclass(frozen=True)
class _Candidate:
    """A remembered color that may give a color of the new grouping its choices."""

    entry: int
    cells: int

    @property
    def rank(self) -> tuple[int, int]:
        """The most cells win, then the latest decision."""
        return self.cells, self.entry


def _recall(memory: ColorMemory, fresh: ColorList) -> ColorList:
    """Apply the memory to a list with no edits."""
    found = fresh.found.cells
    targets = [
        tuple(dict.fromkeys(main_color(part, found) for part in entry.parts))
        for entry in memory.colors
    ]
    shared = [shared_cells(_union(entry.parts), found) for entry in memory.colors]
    # The parts of a joined color may be one color now: it is like any other.
    alone = [index for index, target in enumerate(targets) if len(target) == 1]
    best: dict[int, _Candidate] = {}
    for index in alone:
        source = targets[index][0]
        candidate = _Candidate(index, shared[index][source])
        if source not in best or candidate.rank > best[source].rank:
            best[source] = candidate

    colors = _with_choices(
        fresh,
        {
            source: memory.colors[winner.entry].choices
            for source, winner in best.items()
        },
        {source: winner.entry for source, winner in best.items()},
    )
    fabric = {index for index, group in enumerate(colors.groups) if group.fabric}
    links = {
        index: kept
        for index, target in enumerate(targets)
        if len(kept := tuple(source for source in target if source not in fabric)) > 1
    }
    joined = []
    for sources in _connected(links.values()):
        linked = tuple(index for index, target in links.items() if target[0] in sources)
        winner = max(
            (
                _Candidate(index, sum(shared[index][source] for source in sources))
                for index in (*linked, *alone)
                if index in linked or targets[index][0] in sources
            ),
            key=lambda candidate: candidate.rank,
        ).entry
        lead = next(source for source in targets[winner] if source in sources)
        colors = _join(colors, sources, lead, memory.colors[winner].choices)
        joined.append((sources, winner, linked))

    placed = {frozenset(group.sources): group for group in colors.groups}
    parts = {
        part.sources[0]: part
        for group in colors.groups
        for part in group.parts or (group,)
    }
    choices = tuple(
        CellChoice(cell.row, cell.col, main_color(cell.color, found))
        for cell in memory.cells
    )
    return replace(
        colors.with_cells(choices),
        memory=replace(
            memory,
            shown=tuple(
                ShownColor(
                    frozenset((source,)),
                    part.choices,
                    best[source].entry if source in best else None,
                )
                for source, part in parts.items()
            ),
            joined=tuple(
                ShownColor(sources, placed[sources].choices, winner, linked)
                for sources, winner, linked in joined
            ),
            shown_cells=tuple(choice.source for choice in choices),
        ),
    )


def _connected(links: Iterable[tuple[int, ...]]) -> list[frozenset[int]]:
    """Put together the links that share a color."""
    connected: list[frozenset[int]] = []
    for link in links:
        together = frozenset(link)
        apart = []
        for other in connected:
            if together & other:
                together |= other
            else:
                apart.append(other)
        connected = [*apart, together]
    return connected


def _with_choices(
    fresh: ColorList, choices: dict[int, Choices], age: dict[int, int]
) -> ColorList:
    """Give the colors found their choices, with no symbol used twice.

    When two colors that were never seen together have the same symbol, the
    latest decision has it and the other color gets a free one.
    """
    symbols: dict[int, str] = {}
    for source in sorted(choices, key=lambda source: -age[source]):
        symbol = choices[source].symbol
        if symbol is not None and symbol not in symbols.values():
            symbols[source] = symbol
    waiting = []
    used = set(symbols.values())
    for source, group in enumerate(fresh.groups):
        if source in symbols:
            continue
        if group.symbol in used:
            waiting.append(source)
        else:
            symbols[source] = group.symbol
            used.add(group.symbol)
    position = 0
    for source in waiting:
        while symbol_for(position) in used:
            position += 1
        symbols[source] = symbol_for(position)
        used.add(symbols[source])

    groups = []
    for source, group in enumerate(fresh.groups):
        wanted = choices.get(source, Choices())
        if wanted.symbol != symbols[source]:
            wanted = replace(wanted, symbol=None)
        groups.append(replace(group.with_choices(wanted), symbol=symbols[source]))
    return replace(fresh, groups=tuple(groups))


def _join(
    colors: ColorList, sources: frozenset[int], lead: int, choices: Choices
) -> ColorList:
    """Join colors again as the person had them, with their choices."""

    def place(source: int) -> int:
        return next(i for i, g in enumerate(colors.groups) if source in g.sources)

    colors = colors.merge([place(source) for source in sources], place(lead))
    index = place(lead)
    if choices.thread_chosen:
        colors = colors.set_thread(index, choices.thread)
    if choices.symbol is not None:
        try:
            colors = colors.set_symbol(index, choices.symbol)
        except ValueError:
            # Another color has it now, so this one keeps its own.
            choices = replace(choices, symbol=None)
    group: ColorGroup = colors.groups[index]
    groups = list(colors.groups)
    groups[index] = group.with_choices(choices.over(group.choices))
    return replace(colors, groups=tuple(groups))
