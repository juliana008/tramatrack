"""Read a thread catalog laid out as tables, one color per row (RF40).

The first page says the brand, in "Catálogo de meadas Anchor" or "... DMC".
Each section starts with a title and goes on in pages that repeat the column
headings: "Código", "Cor", "Nome (inglês)", "Nome (português)", "DMC próxima",
"Hex" and so on. Only the sections titled "cores lisas" or "cores sólidas"
are solid colors. A special section gives the color as a hex value or, under
"Tons principais", only as drawings of its tones. A table with neither has no
color and is left out.
"""

import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path

import pymupdf

from tramatrack.application.ports import (
    NoColorChartError,
    ThreadCatalogReader,
    UnreadableCatalogError,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import ANCHOR, DMC, Thread

_BRAND = re.compile(r"catalogo de meadas (anchor|dmc)")
_BRANDS = {"anchor": ANCHOR, "dmc": DMC}
_SOLID = re.compile(r"cores (lisas|solidas)")
_HEX = re.compile(r"#([0-9a-fA-F]{6})")
_DMC_CODE = re.compile(r"[A-Za-z]?\d{1,5}|ecru|blanc", re.IGNORECASE)

MAX_ROW_REACH_PT = 20.0
"""Farthest a line of a cell may be from the middle of its row, in points."""
SAME_LINE_PT = 2.0
"""How far apart words of the same line may be, in points."""

Word = tuple[float, float, str]
"""Left and vertical middle of a word, in points, and its text."""


class PdfThreadTableReader:
    """Implements ThreadCatalogReader for a PDF of catalog tables."""

    def read(self, path: Path) -> list[Thread]:
        """Read every color of the catalog.

        Args:
            path: The catalog file.

        Returns:
            The threads, each code only once.

        Raises:
            UnreadableCatalogError: If the PDF is damaged or protected.
            NoColorChartError: If the PDF is not a catalog of tables.
        """
        try:
            with pymupdf.open(path) as document:
                if document.needs_pass or not document.is_pdf:
                    msg = f"Cannot open {path.name}"
                    raise UnreadableCatalogError(msg)
                return _read_tables(document, path.name)
        except (RuntimeError, ValueError, OSError) as error:
            msg = f"Cannot read PDF {path.name}"
            raise UnreadableCatalogError(msg) from error


class FirstCatalogReader:
    """Implements ThreadCatalogReader by trying readers of several formats."""

    def __init__(self, readers: Sequence[ThreadCatalogReader]) -> None:
        """Use the readers in order.

        Args:
            readers: One for each format.
        """
        self._readers = tuple(readers)

    def read(self, path: Path) -> Sequence[Thread]:
        """Read with the first reader that knows the format of the file.

        Args:
            path: The catalog file.

        Returns:
            The threads read.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If no reader knows the format.
        """
        for reader in self._readers:
            try:
                return reader.read(path)
            except NoColorChartError:
                continue
        msg = f"No thread catalog in {path.name}"
        raise NoColorChartError(msg)


def plain_text(text: str) -> str:
    """Return a text in lower case, without accents or repeated spaces."""
    letters = unicodedata.normalize("NFKD", text)
    kept = "".join(char for char in letters if not unicodedata.combining(char))
    return " ".join(kept.casefold().split())


def _read_tables(document: pymupdf.Document, name: str) -> list[Thread]:
    first = plain_text(str(document[0].get_text())) if document.page_count else ""
    found = _BRAND.search(first)
    threads: dict[str, Thread] = {}
    if found is not None:
        brand = _BRANDS[found.group(1)]
        solid = False
        for number in range(document.page_count):
            page = document[number]
            lines = _lines(page)
            header = next(
                (i for i, line in enumerate(lines) if line[0][2] == "Código"), None
            )
            if header is None:
                continue
            # A page that goes on with a section has no title above the table.
            title = plain_text(
                " ".join(word[2] for line in lines[:header] for word in line)
            )
            if title:
                solid = _SOLID.search(title) is not None
            for thread in _read_page(page, lines[header], brand, solid):
                threads.setdefault(thread.code, thread)
    if not any(thread.solid for thread in threads.values()):
        msg = f"No thread tables in {name}"
        raise NoColorChartError(msg)
    return list(threads.values())


def _words(page: pymupdf.Page) -> list[Word]:
    return [
        (left, (top + bottom) / 2, word)
        for left, top, _right, bottom, word, *_ in page.get_text("words")
    ]


def _lines(page: pymupdf.Page) -> list[list[Word]]:
    """Return the words of the page grouped in lines, from the top down."""
    lines: list[list[Word]] = []
    for word in sorted(_words(page), key=lambda item: item[1]):
        if lines and word[1] - lines[-1][0][1] <= SAME_LINE_PT:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line) for line in lines]


def _columns(header: list[Word]) -> list[tuple[float, str]]:
    """Return where each column starts and its heading, in plain letters."""
    starts = ("codigo", "cor", "nome", "familia", "dmc", "hex", "rgb", "tons", "solida")
    columns: list[tuple[float, str]] = []
    for left, _middle, word in header:
        plain = plain_text(word)
        if plain in starts or plain.startswith("substituta"):
            columns.append((left, plain))
        elif columns:
            columns[-1] = (columns[-1][0], f"{columns[-1][1]} {plain}")
    return columns


def _read_page(
    page: pymupdf.Page, header: list[Word], brand: str, solid: bool
) -> list[Thread]:
    columns = _columns(header)
    headings = [heading for _, heading in columns]
    tones = next(
        (i for i, text in enumerate(headings) if text.startswith("tons")), None
    )
    hex_column = next((i for i, text in enumerate(headings) if text == "hex"), None)
    if len(columns) < 2 or (tones is None and hex_column is None):
        return []
    top = header[0][1]
    # A little to the left of the heading still belongs to its column.
    edges = [left - 1 for left, _ in columns]
    words = [word for word in _words(page) if word[1] > top + SAME_LINE_PT]
    anchors = [word for word in words if edges[0] <= word[0] < edges[1]]
    rows: list[list[list[Word]]] = [[[] for _ in columns] for _ in anchors]
    for word in words:
        near = min(
            range(len(anchors)),
            key=lambda i: abs(anchors[i][1] - word[1]),
            default=None,
        )
        if near is None or abs(anchors[near][1] - word[1]) > MAX_ROW_REACH_PT:
            continue
        column = sum(word[0] >= edge for edge in edges) - 1
        if column >= 0:
            rows[near][column].append(word)
    drawings = page.get_drawings() if tones is not None else []
    threads = []
    for anchor, cells in zip(anchors, rows, strict=True):
        texts = [
            " ".join(word[2] for word in sorted(cell, key=lambda w: (w[1], w[0])))
            for cell in cells
        ]
        if tones is None:
            rgb = hex_color(" ".join(texts))
        else:
            rgb = _middle_tone(drawings, anchor[1], edges[tones])
        if rgb is None:
            continue
        names = [i for i, text in enumerate(headings) if text.startswith("nome")]
        dmc = next(
            (i for i, text in enumerate(headings) if text.startswith("dmc")), None
        )
        threads.append(
            Thread(
                brand,
                texts[0],
                rgb,
                solid=solid,
                # The last name is the Portuguese one, when there are two.
                color_name=texts[names[-1]] if names else "",
                dmc=() if dmc is None else _dmc_codes(texts[dmc]),
            )
        )
    return threads


def hex_color(text: str) -> Rgb | None:
    """Return the first #RRGGBB color of a text, or None without one."""
    found = _HEX.search(text)
    if found is None:
        return None
    value = int(found.group(1), 16)
    return value >> 16, (value >> 8) & 255, value & 255


def _dmc_codes(text: str) -> tuple[str, ...]:
    parts = (part.strip() for part in text.split(","))
    return tuple(part for part in parts if _DMC_CODE.fullmatch(part))


def _middle_tone(
    drawings: Sequence[dict[str, object]], middle: float, left: float
) -> Rgb | None:
    """Return the tone in the middle of the ones drawn in a row."""
    tones = []
    for drawing in drawings:
        fill, rect = drawing.get("fill"), drawing["rect"]
        assert isinstance(rect, pymupdf.Rect)
        if (
            isinstance(fill, tuple)
            and len(fill) == 3
            and rect.x0 >= left - 10
            and rect.y0 <= middle <= rect.y1
        ):
            tones.append((rect.x0, fill))
    if not tones:
        return None
    red, green, blue = sorted(tones)[len(tones) // 2][1]
    return round(red * 255), round(green * 255), round(blue * 255)
