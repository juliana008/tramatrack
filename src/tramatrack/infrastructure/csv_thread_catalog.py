"""Read thread catalogs of any brand from a CSV file.

The first line names the columns: "marca", "código", "nome" and "cor", in any
order, with the color as #RRGGBB. The name may be missing. Spreadsheet
programs in Portuguese separate the columns with semicolons and may not save
in UTF-8, so both kinds of file are read.
"""

import csv
import re
import unicodedata
from pathlib import Path

from tramatrack.application.ports import (
    CatalogColumnsError,
    CatalogRowError,
    NoColorChartError,
    UnreadableCatalogError,
)
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import Thread, ThreadKey, thread_key

EXTENSION = ".csv"
REQUIRED = ("marca", "codigo", "cor")
NAME = "nome"
DELIMITERS = ";,\t"

_HEX = re.compile(r"#[0-9a-fA-F]{6}")


class CsvThreadCatalogReader:
    """Implements ThreadCatalogReader for a CSV with one color per line."""

    def read(self, path: Path) -> list[Thread]:
        """Read every color of the file, which may have several brands.

        Args:
            path: The catalog file.

        Returns:
            The threads, each brand and code only once: the first one.
            Empty when the file has only the headings.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file is not a CSV.
            CatalogColumnsError: If a column is missing.
            CatalogRowError: If a line has no brand, code or valid color.
        """
        if path.suffix.casefold() != EXTENSION:
            msg = f"Not a CSV: {path.name}"
            raise NoColorChartError(msg)
        try:
            lines = _decode(path.read_bytes()).splitlines()
            return _read_lines(lines)
        except (OSError, UnicodeDecodeError, csv.Error) as error:
            msg = f"Cannot read {path.name}"
            raise UnreadableCatalogError(msg) from error


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def _plain(text: str) -> str:
    """Return a heading in lower case and without accents."""
    letters = unicodedata.normalize("NFKD", text.strip().casefold())
    return "".join(char for char in letters if not unicodedata.combining(char))


def _read_lines(lines: list[str]) -> list[Thread]:
    header = lines[0] if lines else ""
    rows = csv.reader(lines, delimiter=max(DELIMITERS, key=header.count))
    headings = [_plain(cell) for cell in next(rows, [])]
    missing = [name for name in REQUIRED if name not in headings]
    if missing:
        msg = f"Missing columns: {', '.join(missing)}"
        raise CatalogColumnsError(msg)
    threads: dict[ThreadKey, Thread] = {}
    for row in rows:
        if not any(cell.strip() for cell in row):
            continue
        cells = dict(zip(headings, (cell.strip() for cell in row), strict=False))
        brand, code, color = (cells.get(name, "") for name in REQUIRED)
        if not brand or not code or not _HEX.fullmatch(color):
            raise CatalogRowError(rows.line_num)
        thread = Thread(brand, code, _rgb(color), color_name=cells.get(NAME, ""))
        threads.setdefault(thread_key(brand, code), thread)
    return list(threads.values())


def _rgb(color: str) -> Rgb:
    red, green, blue = bytes.fromhex(color[1:])
    return red, green, blue
