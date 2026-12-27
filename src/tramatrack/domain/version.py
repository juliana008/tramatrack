"""Versions of the app, and which one is newer."""

import re
from dataclasses import dataclass
from functools import total_ordering

_PATTERN = re.compile(r"v?(\d{1,9})\.(\d{1,9})\.(\d{1,9})(?:[-.]?([a-z][0-9a-z.-]*))?")


class InvalidVersionError(ValueError):
    """The text is not a version of the app."""


@total_ordering
@dataclass(frozen=True, eq=False)
class AppVersion:
    """A version such as 0.1.0 or 0.2.0-beta.1.

    Attributes:
        numbers: The three numbers.
        label: What marks a version before the final one, or an empty text.
    """

    numbers: tuple[int, int, int]
    label: str = ""

    @classmethod
    def parse(cls, text: str) -> "AppVersion":
        """Read a version, with or without the "v" of a release tag.

        Args:
            text: The version.

        Returns:
            The version read.

        Raises:
            InvalidVersionError: If the text is not a version.
        """
        found = _PATTERN.fullmatch(text.strip().lower())
        if found is None:
            msg = f"Not a version: {text!r}"
            raise InvalidVersionError(msg)
        major, minor, patch, label = found.groups()
        return cls((int(major), int(minor), int(patch)), label or "")

    def _key(
        self,
    ) -> tuple[tuple[int, int, int], bool, tuple[tuple[int, int, str], ...]]:
        # Parts of the label are compared as numbers when they are numbers, so
        # that beta.10 comes after beta.2. No label comes after any label.
        parts = tuple(
            (0, int(part), "") if part.isdigit() else (1, 0, part)
            for part in re.findall(r"\d+|[a-z]+", self.label)
        )
        return (self.numbers, not self.label, parts)

    def __eq__(self, other: object) -> bool:
        """Whether both are the same version."""
        if not isinstance(other, AppVersion):
            return NotImplemented
        return self._key() == other._key()

    def __lt__(self, other: "AppVersion") -> bool:
        """Whether this version came before the other."""
        return self._key() < other._key()

    def __hash__(self) -> int:
        """Hash that follows the equality."""
        return hash(self._key())

    def __str__(self) -> str:
        """Return the version as the person reads it."""
        numbers = ".".join(str(number) for number in self.numbers)
        return f"{numbers}-{self.label}" if self.label else numbers
