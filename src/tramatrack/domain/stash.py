"""Skeins of thread the person has at home (RF41)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from tramatrack.domain.threads import Thread, ThreadKey, thread_key

MAX_SKEINS = 999
"""Most skeins of one color, far above what anyone keeps."""


class InvalidStockError(ValueError):
    """The number of skeins is negative or above MAX_SKEINS."""


@dataclass(frozen=True)
class Stock:
    """What the person has of one color.

    Attributes:
        skeins: Whole skeins, not yet started.
    """

    skeins: int = 0

    def __post_init__(self) -> None:
        """Check the number of skeins.

        Raises:
            InvalidStockError: If it is out of range.
        """
        if not 0 <= self.skeins <= MAX_SKEINS:
            msg = f"Skeins must be from 0 to {MAX_SKEINS}, not {self.skeins}"
            raise InvalidStockError(msg)

    @property
    def is_empty(self) -> bool:
        """Whether the person has nothing of this color."""
        return self.skeins == 0

    def add(self, skeins: int) -> "Stock":
        """Return the stock with skeins added, or taken when negative.

        Args:
            skeins: How many to add.

        Returns:
            The new stock, never below zero nor above MAX_SKEINS.
        """
        return replace(self, skeins=min(max(self.skeins + skeins, 0), MAX_SKEINS))


Stash = Mapping[ThreadKey, Stock]
"""The stock of each color the person has something of."""


def stock_of(stash: Stash, thread: Thread) -> Stock:
    """Return what the person has of a thread.

    Args:
        stash: Stock by thread key.
        thread: The thread.

    Returns:
        The stock, empty when the person has none.
    """
    return stash.get(thread_key(thread.brand, thread.code), Stock())


def owned_threads(threads: Iterable[Thread], stash: Stash) -> list[Thread]:
    """Return the threads the person has something of, in the same order.

    Args:
        threads: Threads to filter.
        stash: Stock by thread key.

    Returns:
        The threads with a stock that is not empty.
    """
    return [thread for thread in threads if not stock_of(stash, thread).is_empty]
