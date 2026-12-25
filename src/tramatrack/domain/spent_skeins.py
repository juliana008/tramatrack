"""Skeins of thread spent on a project, and what they teach (RF56)."""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from fractions import Fraction

from tramatrack.domain.stash import MAX_SKEINS, Stock
from tramatrack.domain.threads import ThreadKey


@dataclass(frozen=True)
class SpentReport:
    """What a finished project spent, against what was estimated for it.

    Attributes:
        spent: Skeins spent in the colors the person informed.
        estimated: Whole skeins of the estimate, without any adjustment, for
            the same colors of the whole chart.
    """

    spent: int
    estimated: int


def spent_report(
    spent: Mapping[ThreadKey, int],
    estimated: Mapping[ThreadKey, int],
    informed: Collection[ThreadKey],
) -> SpentReport:
    """Compare what was spent with the estimate, color by color informed.

    Args:
        spent: Skeins spent of each thread.
        estimated: Whole skeins estimated of each thread, without adjustment.
        informed: Threads the person confirmed; a color with no estimate, such
            as one whose thread was changed afterwards, is left out.

    Returns:
        The totals of those colors.
    """
    keys = [key for key in informed if key in estimated]
    return SpentReport(
        sum(spent.get(key, 0) for key in keys), sum(estimated[key] for key in keys)
    )


def adjustment_factor(reports: Iterable[SpentReport]) -> Fraction:
    """Return what later estimates are multiplied by.

    All the projects are added up: 8 skeins spent where 10 were estimated
    gives 80%. A project with nothing spent or nothing estimated says nothing.

    Args:
        reports: One report for each finished project the person informed.

    Returns:
        The factor, 1 while there is nothing to learn from.
    """
    useful = [item for item in reports if item.spent and item.estimated]
    if not useful:
        return Fraction(1)
    return Fraction(
        sum(item.spent for item in useful), sum(item.estimated for item in useful)
    )


def prefill(recorded: int, estimate: int, *, completed: bool, informed: bool) -> int:
    """Return the number a color starts with in the window of skeins spent.

    Args:
        recorded: Skeins already recorded.
        estimate: Whole skeins the app estimates for the color.
        completed: Whether the chart is finished.
        informed: Whether the person already confirmed the project.

    Returns:
        While embroidering, or once confirmed, what was recorded. When the
        project is finished, the recorded ones plus the skein in use, or the
        estimate for a color with no record.
    """
    if not completed or informed:
        return recorded
    return min(recorded + 1, MAX_SKEINS) if recorded else estimate


def change_spent(
    records: tuple[bool, ...], wanted: int, stock: Stock, *, take: bool
) -> tuple[tuple[bool, ...], Stock]:
    """Change the skeins spent of one color, moving them in the stash.

    Args:
        records: One item for each skein spent, oldest first: whether it was
            taken from the stash.
        wanted: Skeins that must be spent now.
        stock: What the person has of the color.
        take: Whether new skeins leave the stash. One the stash does not have
            is still recorded, and the stock never goes below zero.

    Returns:
        The records and the stock afterwards. Removing records, the newest
        first, gives back exactly the ones that were taken.
    """
    wanted = min(max(wanted, 0), MAX_SKEINS)
    kept = list(records[:wanted])
    for taken in records[wanted:]:
        if taken:
            stock = stock.add(1)
    while len(kept) < wanted:
        taken = take and stock.skeins > 0
        if taken:
            stock = replace(stock, skeins=stock.skeins - 1)
        kept.append(taken)
    return tuple(kept), stock
