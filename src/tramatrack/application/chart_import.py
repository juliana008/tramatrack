"""Import of a chart file: PNG, JPG or PDF (RF05)."""

from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Protocol

import numpy as np
import numpy.typing as npt

from tramatrack.application.page_stitching import StitchingError, stitch_pages
from tramatrack.domain.grid import Grid
from tramatrack.domain.grid_size_hint import GridSizeHint
from tramatrack.domain.legend import LegendEntry


class ChartKind(StrEnum):
    """What kind of file a chart came from."""

    IMAGE = "image"
    SCANNED_PDF = "scanned_pdf"
    VECTOR_PDF = "vector_pdf"


@dataclass(frozen=True)
class ExactHalf:
    """A half stitch read from the drawing: a filled triangle in a cell (RF17).

    Attributes:
        row: Row of the cell, from 0 at the top of the image.
        col: Column of the cell, from 0 at the left of the image.
        rgb: The color of the triangle, from 0 to 255.
    """

    row: int
    col: int
    rgb: tuple[int, int, int]


@dataclass(frozen=True)
class CellCode:
    """Text printed inside a cell of a vector chart (RF57).

    Attributes:
        row: Row of the cell, from 0 at the top of the image.
        col: Column of the cell, from 0 at the left of the image.
        text: The text of the cell, in upper case.
    """

    row: int
    col: int
    text: str


@dataclass(frozen=True)
class ExactCells:
    """The grid and cell colors read from the drawing of a vector file (RF16).

    A vector PDF says where each line is and which color fills each cell, so
    they are read as they are, without looking at the pixels.

    Attributes:
        grid: The grid, in pixels of the chart image.
        rgb: rows x cols x 3 colors painted inside the cells, from 0 to 255.
            A cell with nothing painted in it is white, like the paper.
        halves: The triangles that fill half of a cell, apart from rgb.
        codes: The text printed inside cells, which may be a thread code.
    """

    grid: Grid
    rgb: npt.NDArray[np.uint8]
    halves: tuple[ExactHalf, ...] = ()
    codes: tuple[CellCode, ...] = ()


@dataclass(frozen=True)
class ChartImage:
    """A chart as pixels, ready for grid detection.

    Attributes:
        pixels: RGB image, height x width x 3, 8 bits per channel.
        kind: Kind of file the chart came from.
        page_count: Pages of the file (1 for images).
        dpi: Resolution of the file when it says so, else None.
        exact: The grid and cell colors read from a vector drawing, or None
            when the file is a picture or its drawing has no clear grid.
        pages: The pixels of every page, only when the file has more than one.
            ImportChart joins them into one chart (RF15).
        legend: The lines of the legend printed in the file, from the text of
            a PDF (RF13). Empty when the file has none or is only a picture.
        size_hint: The grid size the file states, or its border numbers
            imply (RF58), or None when it says none.
        vector_grid: The grid read from the lines of a vector drawing whose
            cells are pictures, so their colors come from the pixels. None
            when exact has the grid or the file has no drawn grid.
    """

    pixels: npt.NDArray[np.uint8]
    kind: ChartKind
    page_count: int = 1
    dpi: float | None = None
    exact: ExactCells | None = None
    pages: tuple[npt.NDArray[np.uint8], ...] = ()
    legend: tuple[LegendEntry, ...] = ()
    size_hint: GridSizeHint | None = None
    vector_grid: Grid | None = None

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


class PagesNotJoinedError(ChartFileError):
    """The pages of a file could not be joined into one chart (RF15).

    Attributes:
        first_page: The chart made of the first page only, which the person
            may import instead.
    """

    def __init__(self, first_page: "ChartImage") -> None:
        """Keep the first page as the fallback.

        Args:
            first_page: The chart made of the first page only.
        """
        super().__init__("The pages do not overlap in a way that can be joined")
        self.first_page = first_page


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

    def run(self, path: Path, *, first_page_only: bool = False) -> ChartImage:
        """Read a chart file, joining its pages when it has several.

        Args:
            path: The file chosen by the person.
            first_page_only: Use only the first page of a file with several.

        Returns:
            The chart.

        Raises:
            UnsupportedFormatError: If no reader handles the file type.
            UnreadableFileError: If the file cannot be read.
            PagesNotJoinedError: If the pages cannot be joined.
        """
        for reader in self._readers:
            if reader.can_read(path):
                return _join(reader.read(path), first_page_only=first_page_only)
        msg = f"Unsupported file type: {path.suffix or path.name}"
        raise UnsupportedFormatError(msg)


def _join(chart: ChartImage, *, first_page_only: bool) -> ChartImage:
    """Join the pages of a chart into one, or keep the first page."""
    if len(chart.pages) < 2:
        return chart
    first = replace(chart, pages=())
    if first_page_only:
        return first
    try:
        pixels = stitch_pages(chart.pages)
    except StitchingError as error:
        raise PagesNotJoinedError(first) from error
    return replace(first, pixels=pixels, exact=None, vector_grid=None)
