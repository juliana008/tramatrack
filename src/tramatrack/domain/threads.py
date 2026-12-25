"""Embroidery threads of a catalog (RF39)."""

from collections.abc import Iterable
from dataclasses import dataclass

from tramatrack.domain.colors import Rgb
from tramatrack.domain.legend import color_distance

ANCHOR = "Anchor"


class InvalidThreadError(ValueError):
    """A thread has no brand or code, or its color is not a valid RGB value."""


@dataclass(frozen=True)
class Thread:
    """One color of a brand of thread.

    Attributes:
        brand: Brand of the thread, such as "Anchor".
        code: Code of the color as the catalog prints it, zeros included.
        rgb: Approximate color of the thread.
    """

    brand: str
    code: str
    rgb: Rgb

    def __post_init__(self) -> None:
        """Check the thread.

        Raises:
            InvalidThreadError: If the brand or the code is empty, or the
                color is not a valid RGB value.
        """
        if not self.brand.strip() or not self.code.strip():
            msg = "A thread needs a brand and a code"
            raise InvalidThreadError(msg)
        if len(self.rgb) != 3 or any(not 0 <= value <= 255 for value in self.rgb):
            msg = f"Not an RGB color: {self.rgb}"
            raise InvalidThreadError(msg)

    @property
    def name(self) -> str:
        """Brand and code, such as "Anchor 00046"."""
        return f"{self.brand} {self.code}"


ThreadKey = tuple[str, str]
"""Brand and code of a thread, however a legend or a catalog writes them."""


def thread_key(brand: str, code: str) -> ThreadKey:
    """Return the key of a thread, which ignores case and leading zeros.

    Args:
        brand: Brand of the thread.
        code: Code of the color.

    Returns:
        The key, the same for "Anchor 00046" and "anchor 46".
    """
    return brand.casefold(), code.casefold().lstrip("0") or "0"


def search_threads(threads: Iterable[Thread], text: str) -> list[Thread]:
    """Return the threads whose brand and code have every word of a search.

    Args:
        threads: Threads to search.
        text: What the person typed, such as "46" or "anchor 46".

    Returns:
        The threads found, in the same order. All of them for an empty text.
    """
    words = text.casefold().split()
    return [
        thread
        for thread in threads
        if all(word in thread.name.casefold() for word in words)
    ]


def find_thread(threads: Iterable[Thread], brand: str, code: str) -> Thread | None:
    """Return the thread of a brand and code, however the code is written.

    Legends often leave out the leading zeros a catalog prints, so "46" finds
    "00046".

    Args:
        threads: Threads to look in.
        brand: Brand, in any case.
        code: Code of the color.

    Returns:
        The thread, or None when there is none.
    """
    wanted = thread_key(brand, code)
    return next(
        (
            thread
            for thread in threads
            if thread_key(thread.brand, thread.code) == wanted
        ),
        None,
    )


def nearest_threads(threads: Iterable[Thread], rgb: Rgb) -> list[Thread]:
    """Order threads by how alike they look to a color (CIELAB Delta E).

    Args:
        threads: Threads to order.
        rgb: The color to compare them with.

    Returns:
        The threads, the most alike first.
    """
    return sorted(threads, key=lambda thread: color_distance(thread.rgb, rgb))
