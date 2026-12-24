"""Embroidery threads of a catalog (RF39)."""

from collections.abc import Iterable
from dataclasses import dataclass

from tramatrack.domain.colors import Rgb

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
