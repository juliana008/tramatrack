"""Use cases for the skeins the person has (RF41)."""

from tramatrack.application.ports import StashRepository
from tramatrack.domain.stash import Stash, Stock, stock_of
from tramatrack.domain.threads import Thread, thread_key


class ManageStash:
    """Look up and change the stash, saving each change at once."""

    def __init__(self, repository: StashRepository) -> None:
        """Build the use cases.

        Args:
            repository: Where the stash is saved.
        """
        self._repository = repository

    def stash(self) -> Stash:
        """Return the stock of every color the person has something of."""
        return self._repository.load()

    def add_skeins(self, thread: Thread, skeins: int) -> Stock:
        """Add skeins of a thread to the stash, or take them when negative.

        Args:
            thread: The thread.
            skeins: How many to add.

        Returns:
            The stock of the thread now.
        """
        stock = stock_of(self._repository.load(), thread).add(skeins)
        self._repository.save(thread_key(thread.brand, thread.code), stock)
        return stock
