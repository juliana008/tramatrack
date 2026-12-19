from pathlib import Path

import pymupdf

from synthetic.files import unit_rgb
from tramatrack.domain.legend import LegendEntry
from tramatrack.infrastructure.pdf_legend import read_legend
from tramatrack.infrastructure.pdf_reader import PdfChartReader


def _legend_pdf(
    path: Path, lines: list[tuple[tuple[int, int, int] | None, str]]
) -> Path:
    document = pymupdf.open()
    page = document.new_page(width=300, height=400)
    for index, (rgb, text) in enumerate(lines):
        top = 40 + index * 24
        if rgb is not None:
            page.draw_rect(
                pymupdf.Rect(20, top, 36, top + 16), color=None, fill=unit_rgb(rgb)
            )
        page.insert_text((44, top + 12), text, fontname="helv", fontsize=11)
    document.save(path)
    document.close()
    return path


def _read(path: Path) -> tuple[LegendEntry, ...]:
    with pymupdf.open(path) as document:
        return read_legend(document[0])


def test_reads_the_swatch_color_brand_and_code_of_each_line(tmp_path: Path) -> None:
    path = _legend_pdf(
        tmp_path / "legenda.pdf",
        [((200, 30, 40), "DMC 321 Red"), ((20, 90, 180), "Anchor 0132 Blue")],
    )

    assert _read(path) == (
        LegendEntry((200, 30, 40), "DMC", "321"),
        LegendEntry((20, 90, 180), "Anchor", "0132"),
    )


def test_leaves_out_lines_without_swatch_or_without_brand_and_code(
    tmp_path: Path,
) -> None:
    path = _legend_pdf(
        tmp_path / "legenda.pdf",
        [
            (None, "DMC 310 Black"),
            ((10, 10, 10), "Just a title"),
            ((255, 255, 255), "DMC 5200"),
            ((90, 40, 160), "dmc 550"),
        ],
    )

    assert _read(path) == (LegendEntry((90, 40, 160), "DMC", "550"),)


def test_a_page_without_text_has_no_legend(tmp_path: Path) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.draw_rect(pymupdf.Rect(10, 10, 26, 26), fill=(1, 0, 0))
    document.save(tmp_path / "vazio.pdf")
    document.close()

    assert _read(tmp_path / "vazio.pdf") == ()


def test_the_pdf_reader_gives_the_legend_of_every_page(tmp_path: Path) -> None:
    path = tmp_path / "duas.pdf"
    document = pymupdf.open()
    for rgb, text in [((200, 30, 40), "DMC 321"), ((20, 90, 180), "DMC 798")]:
        page = document.new_page(width=300, height=400)
        page.draw_rect(pymupdf.Rect(20, 40, 36, 56), color=None, fill=unit_rgb(rgb))
        page.insert_text((44, 52), text, fontname="helv", fontsize=11)
    document.save(path)
    document.close()

    chart = PdfChartReader().read(path)

    assert [entry.code for entry in chart.legend] == ["321", "798"]


def test_reads_the_stitch_count_at_the_end_of_a_line(tmp_path: Path) -> None:
    path = _legend_pdf(
        tmp_path / "legenda.pdf",
        [
            ((200, 30, 40), "DMC 321 Red 1.234 pontos"),
            ((20, 90, 180), "Anchor 0132 Blue 85"),
            ((10, 120, 60), "DMC 699 Green"),
        ],
    )

    assert [entry.stitches for entry in _read(path)] == [1234, 85, None]
