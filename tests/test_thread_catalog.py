"""Thread catalog (RF39), with invented catalogs drawn by the tests."""

from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.ports import NoColorChartError, UnreadableCatalogError
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.colors import Rgb
from tramatrack.domain.threads import InvalidThreadError, Thread, search_threads
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.threads_page import ThreadsPage

ROWS = 20


def _colors(count: int, start: int = 10001, seed: int = 1) -> dict[str, Rgb]:
    values = np.random.default_rng(seed).integers(20, 236, (count, 3)).tolist()
    return {str(start + i): (r, g, b) for i, (r, g, b) in enumerate(values)}


def _add_chart(document: pymupdf.Document, colors: Mapping[str, Rgb]) -> None:
    """Draw a page of textured swatches, each with its code to the right."""
    page = document.new_page(width=700, height=500)
    page.insert_text((20, 20), "BORDADO 96", fontsize=11)
    for index, (code, rgb) in enumerate(colors.items()):
        col, row = divmod(index, ROWS)
        left, top = 20 + col * 100, 40 + row * 20
        # Threads with light and shadow around the color, on white corners.
        pixels = np.empty((24, 86, 3), dtype=np.uint8)
        pixels[:] = rgb
        pixels[::4] = np.clip(np.add(rgb, 18), 0, 255)
        pixels[2::4] = np.clip(np.subtract(rgb, 18), 0, 255)
        pixels[:, :6] = pixels[:, -6:] = 255
        page.insert_image(
            pymupdf.Rect(left, top, left + 43, top + 12),
            pixmap=pymupdf.Pixmap(pymupdf.csRGB, 86, 24, pixels.tobytes(), False),
        )
        page.insert_text((left + 48, top + 9), code, fontsize=7)


def _catalog(path: Path, pages: Sequence[str | Mapping[str, Rgb]]) -> Path:
    document = pymupdf.open()
    for content in pages:
        if isinstance(content, str):
            document.new_page().insert_text((40, 60), content)
        else:
            _add_chart(document, content)
    document.save(path)
    document.close()
    return path


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "data" / "tramatrack.db") as database:
        yield database


@pytest.fixture
def catalog(database: Database) -> ManageThreadCatalog:
    return ManageThreadCatalog(
        PdfThreadCatalogReader(), SqliteThreadRepository(database)
    )


def test_reads_the_code_and_color_of_every_swatch(tmp_path: Path) -> None:
    colors = _colors(50)
    path = _catalog(tmp_path / "c.pdf", ["Anchor Mouliné", colors])

    threads = PdfThreadCatalogReader().read(path)

    assert {thread.code for thread in threads} == set(colors)
    assert {thread.brand for thread in threads} == {"Anchor"}
    for thread in threads:
        assert np.abs(np.subtract(thread.rgb, colors[thread.code])).max() <= 4


def test_finds_the_chart_among_the_charts_of_other_threads(tmp_path: Path) -> None:
    sewing = _colors(100, start=50001)
    stand = _colors(35, start=60001)
    colors = _colors(60)
    path = _catalog(
        tmp_path / "c.pdf",
        ["Linha de costura", sewing, "ANCHOR  MOULINÉ", stand, colors, sewing],
    )

    threads = PdfThreadCatalogReader().read(path)

    assert {thread.code for thread in threads} == set(colors)


def test_a_repeated_code_counts_once(tmp_path: Path) -> None:
    path = _catalog(tmp_path / "c.pdf", ["Anchor Mouliné", _colors(40)])
    with pymupdf.open(path) as document:
        document[1].insert_text((300, 480), "10001", fontsize=7)
        document.save(tmp_path / "d.pdf")

    assert len(PdfThreadCatalogReader().read(tmp_path / "d.pdf")) == 40


@pytest.mark.parametrize(
    "pages",
    [
        ["Um texto qualquer com 12345"],
        ["Anchor Mouliné, artigo 12345"],
        ["Linha de costura", _colors(60)],
        ["Anchor Mouliné", _colors(10)],
    ],
    ids=["other-pdf", "no-chart", "other-thread", "few-colors"],
)
def test_a_pdf_without_the_chart_is_refused(
    tmp_path: Path, pages: list[str | dict[str, Rgb]]
) -> None:
    with pytest.raises(NoColorChartError):
        PdfThreadCatalogReader().read(_catalog(tmp_path / "c.pdf", pages))


def test_a_file_that_does_not_open_is_unreadable(tmp_path: Path) -> None:
    broken = tmp_path / "c.pdf"
    broken.write_bytes(b"not a pdf")
    locked = tmp_path / "locked.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(locked, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="x")

    for path in (broken, locked, tmp_path / "missing.pdf"):
        with pytest.raises(UnreadableCatalogError):
            PdfThreadCatalogReader().read(path)


def test_importing_replaces_the_catalog_and_a_failure_keeps_it(
    tmp_path: Path, catalog: ManageThreadCatalog
) -> None:
    first = _catalog(tmp_path / "a.pdf", ["Anchor Mouliné", _colors(40)])
    second = _catalog(tmp_path / "b.pdf", ["Anchor Mouliné", _colors(45, 10011)])

    assert catalog.import_catalog(first) == 40
    assert catalog.import_catalog(second) == 45
    with pytest.raises(NoColorChartError):
        catalog.import_catalog(_catalog(tmp_path / "c.pdf", ["Nada"]))

    codes = [thread.code for thread in catalog.threads()]
    assert codes == [str(code) for code in range(10011, 10056)]


def test_search_matches_every_word_in_the_brand_and_code() -> None:
    threads = [
        Thread("Anchor", code, (1, 2, 3)) for code in ("00046", "00146", "00200")
    ]

    def found(text: str) -> list[str]:
        return [thread.code for thread in search_threads(threads, text)]

    assert found("") == ["00046", "00146", "00200"]
    assert found("46") == ["00046", "00146"]
    assert found(" ANCHOR 0046 ") == ["00046"]
    assert found("999") == []


@pytest.mark.parametrize(
    ("brand", "code", "rgb"),
    [("", "1", (0, 0, 0)), ("Anchor", " ", (0, 0, 0)), ("Anchor", "1", (0, 0, 256))],
)
def test_an_invalid_thread_is_refused(brand: str, code: str, rgb: Rgb) -> None:
    with pytest.raises(InvalidThreadError):
        Thread(brand, code, rgb)


def _shown(page: ThreadsPage) -> list[str]:
    """Return the names of the rows that are not hidden."""
    names = []
    for row in range(page.table.rowCount()):
        item = page.table.item(row, 1)
        if item is not None and not page.table.isRowHidden(row):
            names.append(item.text())
    return names


def test_the_screen_imports_shows_and_searches_the_catalog(
    qapp: QApplication, tmp_path: Path, catalog: ManageThreadCatalog
) -> None:
    good = _catalog(tmp_path / "a.pdf", ["Anchor Mouliné", _colors(40)])
    bad = _catalog(tmp_path / "b.pdf", ["Nada"])
    broken = tmp_path / "c.pdf"
    broken.write_bytes(b"not a pdf")
    answers: list[Path | None] = [None, bad, good, broken]
    window = MainWindow(thread_catalog=catalog, choose_catalog=lambda: answers.pop(0))
    page = window.threads_page
    assert not page.nothing.isHidden()
    assert page.change_button.isHidden() and page.search.isHidden()

    page.import_button.click()
    assert page.toast.isHidden()
    page.import_button.click()
    assert "Não encontrei a cartela" in page.toast.message.text()
    assert not page.nothing.isHidden()

    page.import_button.click()
    assert page.toast.message.text() == "40 cores importadas."
    assert page.nothing.isHidden()
    assert page.summary.text() == "40 cores no catálogo"
    assert page.table.rowCount() == 40
    item = page.table.item(0, 1)
    assert item is not None and item.text() == "Anchor 10001"

    page.search.setText("10040")
    assert _shown(page) == ["Anchor 10040"]
    page.search.setText("999")
    assert page.table.isHidden() and not page.no_match.isHidden()
    assert not page.change_button.isHidden()

    page.search.clear()
    page.change_button.click()
    assert "Não consegui abrir" in page.toast.message.text()
    assert page.table.rowCount() == 40

    again = MainWindow(thread_catalog=catalog)
    assert again.threads_page.table.rowCount() == 40
