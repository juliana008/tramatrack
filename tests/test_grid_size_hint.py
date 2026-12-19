from pathlib import Path

import pymupdf
import pytest

from tramatrack.domain.grid_size_hint import (
    GridSizeHint,
    count_from_numbers,
    parse_size_text,
)
from tramatrack.infrastructure.pdf_reader import PdfChartReader


@pytest.mark.parametrize(
    ("text", "size"),
    [
        ("Pattern size: 48 x 57", (48, 57)),
        ("Design Size 120 × 90 stitches", (120, 90)),
        ("Tamanho: 80 x 60 pontos", (80, 60)),
        ("title\nSize: 48w x 57h", (48, 57)),
    ],
)
def test_reads_a_written_size(text: str, size: tuple[int, int]) -> None:
    hint = parse_size_text(text)

    assert hint is not None
    assert (hint.cols, hint.rows) == size


@pytest.mark.parametrize(
    "text",
    [
        "Size: 20 x 30 cm",
        "Size: 8 x 10 inches",
        'Pattern size: 8 x 10"',
        "Pattern size: 20 x 30mm",
        "Size: 5 x 7 “",
        "no size here",
        "Size: 0 x 10",
    ],
)
def test_ignores_physical_sizes_and_other_text(text: str) -> None:
    assert parse_size_text(text) is None


def test_a_physical_size_does_not_hide_a_later_count() -> None:
    hint = parse_size_text("Size: 20 x 30 cm\nPattern size: 48 x 57")

    assert hint is not None
    assert (hint.cols, hint.rows) == (48, 57)


def test_border_numbers_give_the_count_only_when_every_cell_is_numbered() -> None:
    assert count_from_numbers([3, 1, 2, 5, 4, 6]) == 6
    assert count_from_numbers([10, 20, 30, 40, 50]) is None
    assert count_from_numbers([1, 2, 3]) is None
    assert count_from_numbers([1, 2, 3, 4, 6]) is None


def _pdf(path: Path, text: str | None, cols: int = 0, rows: int = 0) -> Path:
    document = pymupdf.open()
    page = document.new_page(width=600, height=800)
    if text:
        page.insert_text((40, 40), text, fontname="helv", fontsize=11)
    for number in range(1, cols + 1):
        page.insert_text((40 + number * 14, 100), str(number), fontsize=6)
    for number in range(1, rows + 1):
        page.insert_text((20, 100 + number * 14), str(number), fontsize=6)
    document.save(path)
    document.close()
    return path


def test_the_pdf_reader_gives_the_written_size(tmp_path: Path) -> None:
    chart = PdfChartReader().read(_pdf(tmp_path / "a.pdf", "Pattern size: 48 x 57"))

    assert chart.size_hint is not None
    assert (chart.size_hint.cols, chart.size_hint.rows) == (48, 57)


def test_the_pdf_reader_gives_the_size_from_border_numbers(tmp_path: Path) -> None:
    chart = PdfChartReader().read(_pdf(tmp_path / "b.pdf", None, cols=12, rows=9))

    assert chart.size_hint == GridSizeHint(12, 9, "numbers along the borders")


def test_the_pdf_reader_gives_no_hint_when_the_file_says_nothing(
    tmp_path: Path,
) -> None:
    chart = PdfChartReader().read(_pdf(tmp_path / "c.pdf", "Just a title"))

    assert chart.size_hint is None
