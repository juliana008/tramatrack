"""Whether the stash covers what the projects ask for (RF44, RF45)."""

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction

from tramatrack.domain.skeins_needed import ColorLeft, SkeinNeed, skeins_of_thread
from tramatrack.domain.stash import QUARTERS, Stash, Stock, stock_of
from tramatrack.domain.threads import Thread, thread_key


def skeins_to_buy(needed: int, stock: Stock) -> int:
    """Return the whole skeins still to buy of one color.

    A started skein counts as the fraction left of it.

    Args:
        needed: Whole skeins the projects ask for, from skeins_of_thread.
        stock: What the person has of the color.

    Returns:
        The skeins to buy; 0 when the stock covers the need.
    """
    have = stock.skeins + Fraction(stock.started, QUARTERS)
    return max(math.ceil(needed - have), 0)


def colors_left_out(
    colors: Iterable[ColorLeft], catalog: Iterable[Thread]
) -> tuple[str, ...]:
    """Return the colors that no thread of the catalog counts.

    Args:
        colors: Colors a project still has to stitch.
        catalog: Threads of the catalog.

    Returns:
        The names of the colors with no thread, or with a thread the catalog
        does not have, such as a DMC one.
    """
    known = {thread_key(thread.brand, thread.code) for thread in catalog}
    return tuple(color.name for color in colors if color.thread not in known)


@dataclass(frozen=True)
class Purchase:
    """What is still to buy of one thread.

    Attributes:
        thread: The thread.
        skeins: Whole skeins to buy, at least 1.
    """

    thread: Thread
    skeins: int


def shopping_list(
    needs: Sequence[SkeinNeed], catalog: Iterable[Thread], stash: Stash
) -> list[Purchase]:
    """Return what is still to buy for some projects (RF45).

    The projects are added up before rounding, and the stash is taken off once.

    Args:
        needs: What each project asks for.
        catalog: Threads of the catalog.
        stash: What the person has.

    Returns:
        The threads that are missing, in the order of the catalog.
    """
    purchases = []
    for thread in catalog:
        needed = skeins_of_thread(needs, thread_key(thread.brand, thread.code))
        skeins = skeins_to_buy(needed, stock_of(stash, thread))
        if skeins:
            purchases.append(Purchase(thread, skeins))
    return purchases
