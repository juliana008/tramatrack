"""Use cases for the thread catalog the person imports (RF39, ADR 004)."""

from pathlib import Path

from tramatrack.application.ports import (
    NoColorChartError,
    ThreadCatalogReader,
    ThreadRepository,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import Thread, nearest_threads, search_threads


class ManageThreadCatalog:
    """Import the catalog and look threads up in it."""

    def __init__(self, reader: ThreadCatalogReader, threads: ThreadRepository) -> None:
        """Build the use cases.

        Args:
            reader: Reads the catalog file.
            threads: Where the threads read from it are saved.
        """
        self._reader = reader
        self._threads = threads

    def import_catalog(self, path: Path) -> int:
        """Read a catalog and replace the saved one.

        The saved catalog is kept when the new one cannot be read.

        Args:
            path: The catalog file.

        Returns:
            How many threads the catalog has.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file has no thread color chart.
        """
        threads = self._reader.read(path)
        if not threads:
            msg = f"No threads in {path.name}"
            raise NoColorChartError(msg)
        self._threads.replace_all(threads)
        return len(threads)

    def threads(self) -> list[Thread]:
        """Return every thread of the catalog, ordered by brand and code."""
        return self._threads.list()

    def search(self, text: str) -> list[Thread]:
        """Return the threads whose brand and code match a search.

        Args:
            text: What the person typed.

        Returns:
            The threads found, ordered by brand and code.
        """
        return search_threads(self._threads.list(), text)

    def nearest(self, rgb: Rgb, text: str = "") -> list[Thread]:
        """Return the threads that match a search, the most alike first (RF20).

        Args:
            rgb: The color to compare them with.
            text: What the person typed.

        Returns:
            The threads found.
        """
        return nearest_threads(self.search(text), rgb)
