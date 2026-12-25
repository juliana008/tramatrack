"""Skeins of thread a project asks for (RF43).

The numbers are fractions, so that a color that needs exactly 2 skeins is not
rounded up to 3 by the error of floating point.
"""

import math
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction

from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.threads import ThreadKey, thread_key

STITCHES_PER_SKEIN = {11: 1375, 14: 1750, 16: 2000, 18: 2250}
"""Stitches a skein gives on each Aida fabric with REFERENCE_STRANDS."""
REFERENCE_STRANDS = 2
SPARE = Fraction(20, 100)
"""Extra thread added to every color, for the ends and the mistakes."""
HALF = Fraction(1, 2)
"""What a half stitch counts as."""


@dataclass(frozen=True)
class ColorStitches:
    """Stitches made with one thread.

    Attributes:
        thread: Key of the thread, or None for a color linked to no thread.
        stitches: How many; a half stitch counts as half.
    """

    thread: ThreadKey | None
    stitches: Fraction


@dataclass(frozen=True)
class ColorLeft:
    """A color of a chart with stitches still to do.

    Attributes:
        name: Name of the color.
        thread: Key of its thread, or None for a color linked to no thread.
    """

    name: str
    thread: ThreadKey | None


@dataclass(frozen=True)
class SkeinNeed:
    """The skeins a project asks for, not rounded yet.

    Attributes:
        by_thread: Skeins of each thread.
        unlinked: Skeins of each color that is linked to no thread.
    """

    by_thread: Mapping[ThreadKey, Fraction]
    unlinked: tuple[Fraction, ...] = ()

    @property
    def total(self) -> int:
        """Whole skeins to have for the project, each color rounded up."""
        return sum(map(math.ceil, (*self.by_thread.values(), *self.unlinked)))


def _left_by_color(
    chart: StitchChart, done: Iterable[tuple[int, int]]
) -> Iterator[tuple[ColorLeft, Fraction]]:
    """Give each color with something to stitch, and how much is left of it."""
    progress = StitchProgress(chart, done)
    halves = Counter(
        half.color for half in chart.halves if not progress.is_done(half.row, half.col)
    )
    for index, color in enumerate(chart.colors):
        if color.fabric:
            continue
        stitches = progress.count_of_color(index).missing + halves[index] * HALF
        if not stitches:
            continue
        linked = color.brand and color.code
        key = thread_key(color.brand, color.code) if linked else None
        yield ColorLeft(color.name, key), stitches


def colors_left(
    chart: StitchChart, done: Iterable[tuple[int, int]] = ()
) -> tuple[ColorLeft, ...]:
    """Return the colors still to stitch, without the fabric.

    Args:
        chart: The chart.
        done: Stitches done, as (row, col) pairs; empty counts the whole chart.

    Returns:
        The colors, in the order of the chart.
    """
    return tuple(color for color, _ in _left_by_color(chart, done))


def stitches_left(
    chart: StitchChart, done: Iterable[tuple[int, int]] = ()
) -> tuple[ColorStitches, ...]:
    """Count the stitches still to do with each thread, without the fabric.

    Colors linked to the same thread are counted together. A half stitch has
    no mark of its own: it is done when its cell is.

    Args:
        chart: The chart.
        done: Stitches done, as (row, col) pairs; empty counts the whole chart.

    Returns:
        The stitches of each thread, then of each color without a thread.
        Threads with nothing left are left out.
    """
    linked: dict[ThreadKey, Fraction] = {}
    unlinked = []
    for color, stitches in _left_by_color(chart, done):
        if color.thread is None:
            unlinked.append(ColorStitches(None, stitches))
        else:
            linked[color.thread] = linked.get(color.thread, Fraction(0)) + stitches
    return (*(ColorStitches(*item) for item in linked.items()), *unlinked)


def skeins_for(
    stitches: Fraction, setup: FabricSetup, factor: Fraction = Fraction(1)
) -> Fraction:
    """Return the skeins some stitches use, with the extra thread.

    Args:
        stitches: How many stitches.
        setup: Fabric and strands of the project.
        factor: Adjustment learned from the skeins spent (RF56).

    Returns:
        The skeins, not rounded.
    """
    per_skein = Fraction(
        STITCHES_PER_SKEIN[setup.count] * REFERENCE_STRANDS, setup.strands
    )
    return stitches / per_skein * (1 + SPARE) * factor


def skein_need(
    stitches: Iterable[ColorStitches],
    setup: FabricSetup,
    factor: Fraction = Fraction(1),
) -> SkeinNeed:
    """Turn the stitches of a project into the skeins it asks for.

    Args:
        stitches: Stitches of each thread, from stitches_left.
        setup: Fabric and strands of the project.
        factor: Adjustment learned from the skeins spent (RF56).

    Returns:
        The skeins, not rounded.
    """
    by_thread = {}
    unlinked = []
    for color in stitches:
        skeins = skeins_for(color.stitches, setup, factor)
        if color.thread is None:
            unlinked.append(skeins)
        else:
            by_thread[color.thread] = skeins
    return SkeinNeed(by_thread, tuple(unlinked))


def skeins_of_thread(needs: Iterable[SkeinNeed], thread: ThreadKey) -> int:
    """Return the whole skeins of one thread that some projects ask for.

    The projects are added up before rounding, since the rest of a skein
    of one project serves another.

    Args:
        needs: What each project asks for.
        thread: Key of the thread.

    Returns:
        The skeins, rounded up; 0 when no project uses the thread.
    """
    return math.ceil(
        sum((need.by_thread.get(thread, Fraction(0)) for need in needs), Fraction(0))
    )
