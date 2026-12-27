"""Use cases for the thread catalogs, bundled or imported (RF39, ADR 004)."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from tramatrack.application.ports import (
    NoColorChartError,
    ThreadCatalogReader,
    ThreadRepository,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.equivalents import dmc_equivalent
from tramatrack.domain.threads import (
    ANCHOR,
    DMC,
    Thread,
    nearest_threads,
    search_threads,
    thread_key,
)


@dataclass(frozen=True)
class ImportedCatalog:
    """What an import brought in.

    Attributes:
        brand: Brand recognized in the file.
        count: How many threads it has.
    """

    brand: str
    count: int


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

    def import_catalog(self, path: Path) -> ImportedCatalog:
        """Read a catalog and replace the saved one of the same brand.

        The saved catalogs are kept when the new one cannot be read.

        Args:
            path: The catalog file.

        Returns:
            The brand recognized and how many threads it has.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file has no thread color chart.
        """
        threads = self._reader.read(path)
        if not threads:
            msg = f"No threads in {path.name}"
            raise NoColorChartError(msg)
        self._threads.replace_brands(threads)
        return ImportedCatalog(threads[0].brand, len(threads))

    def threads(self, brand: str = ANCHOR) -> list[Thread]:
        """Return the threads of one brand, ordered by code.

        Anchor, the main catalog, is what projects and suggestions use.

        Args:
            brand: The brand wanted.
        """
        return [thread for thread in self._threads.list() if thread.brand == brand]

    def search(self, text: str) -> list[Thread]:
        """Return the Anchor threads whose code matches a search.

        Args:
            text: What the person typed.

        Returns:
            The threads found, ordered by code.
        """
        return search_threads(self.threads(), text)

    def nearest(self, rgb: Rgb, text: str = "") -> list[Thread]:
        """Return the threads that match a search, the most alike first (RF20).

        Args:
            rgb: The color to compare them with.
            text: What the person typed.

        Returns:
            The threads found, the solid ones first.
        """
        return nearest_threads(self.search(text), rgb)

    def dmc_equivalents(self) -> Callable[[str, str], str]:
        """Return how to look up the DMC code suggested for a thread (RF40).

        Returns:
            A function of brand and code that gives the DMC code, or an empty
            text when there is nothing to suggest. It reads the catalogs once.
        """
        dmc_threads = self.threads(DMC)
        anchor = {thread_key(item.brand, item.code): item for item in self.threads()}

        def equivalent(brand: str, code: str) -> str:
            thread = anchor.get(thread_key(brand, code)) if code else None
            return "" if thread is None else dmc_equivalent(thread, dmc_threads)

        return equivalent
