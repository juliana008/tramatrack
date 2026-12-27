"""Use cases for the thread catalogs, bundled or imported (RF39, ADR 004)."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from tramatrack.application.ports import (
    UNKNOWN_BRAND,
    CatalogBrandError,
    NoColorChartError,
    ThreadCatalogReader,
    ThreadRepository,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.equivalents import equivalent_name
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

    def __init__(
        self,
        reader: ThreadCatalogReader,
        threads: ThreadRepository,
        chosen_brand: Callable[[], str] = lambda: ANCHOR,
    ) -> None:
        """Build the use cases.

        Args:
            reader: Reads the catalog file.
            threads: Where the threads read from it are saved.
            chosen_brand: Gives the main brand the person chose.
        """
        self._reader = reader
        self._threads = threads
        self._chosen_brand = chosen_brand

    def import_catalog(self, path: Path, brand: str = "") -> ImportedCatalog:
        """Read a catalog and replace the saved ones of the same brands.

        A brand already known keeps its spelling, so that "anchor" does not
        become another brand. The saved catalogs are kept when the new one
        cannot be read.

        Args:
            path: The catalog file.
            brand: Brand the person gave, for a file that does not say it.

        Returns:
            The brands of the file and how many threads it has.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file has no thread color chart.
            CatalogColumnsError: If a table does not have every column.
            CatalogRowError: If a line of a table is not a valid thread.
            CatalogBrandError: If the file does not say its brand and none
                was given.
        """
        threads = self._reader.read(path)
        if not threads:
            msg = f"No threads in {path.name}"
            raise NoColorChartError(msg)
        given = " ".join(brand.split())
        if any(item.brand == UNKNOWN_BRAND for item in threads):
            if not given:
                msg = f"No brand in {path.name}"
                raise CatalogBrandError(msg)
            threads = [
                replace(item, brand=given) if item.brand == UNKNOWN_BRAND else item
                for item in threads
            ]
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

    def main_brand(self) -> str:
        """Return the main brand, Anchor when the chosen one has no catalog."""
        chosen = self._chosen_brand()
        return chosen if chosen in self.brands() else ANCHOR

    def threads(self, brand: str = "") -> list[Thread]:
        """Return the threads of one brand, ordered by code.

        Args:
            brand: The brand wanted. The main one, which suggestions use, when
                empty.
        """
        wanted = brand or self.main_brand()
        return [thread for thread in self._threads.list() if thread.brand == wanted]

    def all_threads(self) -> list[Thread]:
        """Return the threads of every brand, the main one first."""
        main = self.main_brand()
        return sorted(self._threads.list(), key=lambda thread: thread.brand != main)

    def search(self, text: str) -> list[Thread]:
        """Return the threads of the main brand whose code matches a search.

        Args:
            text: What the person typed.

        Returns:
            The threads found, ordered by code.
        """
        return search_threads(self.threads(), text)

    def nearest(self, rgb: Rgb, text: str = "", brand: str = "") -> list[Thread]:
        """Return the threads that match a search, the most alike first (RF20).

        Args:
            rgb: The color to compare them with.
            text: What the person typed.
            brand: Brand of the thread the color has now. Its threads can be
                picked too, so a project can stay in the brand it started with.

        Returns:
            The threads found, the solid ones first.
        """
        found = self.search(text)
        if brand and brand.casefold() != self.main_brand().casefold():
            same = (
                thread
                for thread in self._threads.list()
                if thread.brand.casefold() == brand.casefold()
            )
            found += search_threads(same, text)
        return nearest_threads(found, rgb)

    def equivalents(self, brand: str) -> Callable[[str, str], str]:
        """Return how to look up the equivalent suggested for a thread (RF40).

        Args:
            brand: Brand of the equivalents, or an empty text for none.

        Returns:
            A function of brand and code that gives a name such as "DMC 666",
            or an empty text when there is nothing to suggest. Only threads of
            the main brand have equivalents. It reads the catalogs once.
        """
        if not brand:
            return lambda _brand, _code: ""
        wanted = self.threads(brand)
        main = {thread_key(item.brand, item.code): item for item in self.threads()}

        def equivalent(own_brand: str, code: str) -> str:
            thread = main.get(thread_key(own_brand, code)) if code else None
            return "" if thread is None else equivalent_name(thread, brand, wanted)

        return equivalent
