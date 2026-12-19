"""Import of a chart file: PNG, JPG or PDF (RF05)."""

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt


class ChartKind(StrEnum):
    """What kind of file a chart came from."""

    IMAGE = "image"
    SCANNED_PDF = "scanned_pdf"
    VECTOR_PDF = "vector_pdf"


@dataclass(frozen=True)
class ChartImage:
    """A chart as pixels, ready for grid detection.

    Attributes:
        pixels: RGB image, height x width x 3, 8 bits per channel.
        kind: Kind of file the chart came from.
        page_count: Pages of the file (1 for images). Only the first page is
            read.
        dpi: Resolution of the file when it says so, else None.
    """

    pixels: npt.NDArray[np.uint8]
    kind: ChartKind
    page_count: int = 1
    dpi: float | None = None

    @property
    def width(self) -> int:
        """Width in pixels."""
        return int(self.pixels.shape[1])

    @property
    def height(self) -> int:
        """Height in pixels."""
        return int(self.pixels.shape[0])


class ChartFileError(Exception):
    """A chart file could not be imported."""


class UnsupportedFormatError(ChartFileError):
    """The file is not a PNG, JPG or PDF."""


class UnreadableFileError(ChartFileError):
    """The file is damaged, protected, empty or not what its name says."""


class ChartReader(Protocol):
    """Reads one file format into a ChartImage (ADR 001).

    A new format is a new implementation, without changing the others.
    """

    def can_read(self, path: Path) -> bool:
        """Say whether this reader handles the file, by its extension."""
        ...

    def read(self, path: Path) -> ChartImage:
        """Read a chart file.

        Args:
            path: The file.

        Returns:
            The chart.

        Raises:
            UnreadableFileError: If the content cannot be read.
        """
        ...


class ImportChart:
    """Use case: open the file a person chose as a chart."""

    def __init__(self, readers: list[ChartReader]) -> None:
        """Use the readers, tried in order.

        Args:
            readers: One reader per supported format.
        """
        self._readers = readers

    def run(self, path: Path) -> ChartImage:
        """Read a chart file.

        Args:
            path: The file chosen by the person.

        Returns:
            The chart.

        Raises:
            UnsupportedFormatError: If no reader handles the file type.
            UnreadableFileError: If the file cannot be read.
        """
        for reader in self._readers:
            if reader.can_read(path):
                return reader.read(path)
        msg = f"Unsupported file type: {path.suffix or path.name}"
        raise UnsupportedFormatError(msg)
