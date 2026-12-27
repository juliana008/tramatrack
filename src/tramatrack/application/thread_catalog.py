"""Use cases for the thread catalogs, bundled or imported (RF39, ADR 004)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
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
        brands: Brands of the file, in its order.
        count: How many threads it has.
    """

    brands: tuple[str, ...]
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
        """Read a catalog and replace the saved ones of the same brands.

        A brand already known keeps its spelling, so that "anchor" does not
        become another brand. The saved catalogs are kept when the new one
        cannot be read.

        Args:
            path: The catalog file.

        Returns:
            The brands of the file and how many threads it has.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file has no thread color chart.
            CatalogColumnsError: If a table does not have every column.
            CatalogRowError: If a line of a table is not a valid thread.
        """
        threads = self._reader.read(path)
        if not threads:
            msg = f"No threads in {path.name}"
            raise NoColorChartError(msg)
        spelled = {brand.casefold(): brand for brand in self.brands()}
        threads = [
            replace(item, brand=spelled.setdefault(item.brand.casefold(), item.brand))
            for item in threads
        ]
        self._threads.replace_brands(threads)
        brands = tuple(dict.fromkeys(item.brand for item in threads))
        return ImportedCatalog(brands, len(threads))

    def brands(self) -> list[str]:
        """Return the brands to show: Anchor, DMC and then the other ones.

        Anchor and DMC are there even without a catalog.
        """
        others = {item.brand for item in self._threads.list()} - {ANCHOR, DMC}
        return [ANCHOR, DMC, *sorted(others, key=str.casefold)]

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
