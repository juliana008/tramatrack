"""Whether the stash covers what the projects ask for (RF44)."""

import math
from collections.abc import Iterable
from fractions import Fraction

from tramatrack.domain.skeins_needed import ColorLeft
from tramatrack.domain.stash import QUARTERS, Stock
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
