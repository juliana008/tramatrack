from pathlib import Path

import numpy as np
import pymupdf
import pytest
from PIL import Image

from synthetic.files import save_image, save_scanned_pdf, save_vector_pdf
from synthetic.generator import ChartSpec, SyntheticChart, generate
from tramatrack.application.chart_import import (
    ChartKind,
    ImportChart,
    PagesNotJoinedError,
    UnreadableFileError,
    UnsupportedFormatError,
)
from tramatrack.infrastructure.image_reader import ImageChartReader
from tramatrack.infrastructure.pdf_reader import PdfChartReader


@pytest.fixture
def chart() -> SyntheticChart:
    return generate(ChartSpec(seed=1))


@pytest.fixture
def importer() -> ImportChart:
    return ImportChart([ImageChartReader(), PdfChartReader()])


def test_png_is_read_exactly(
    tmp_path: Path, chart: SyntheticChart, importer: ImportChart
) -> None:
    path = save_image(chart, tmp_path / "grafico.png")

    result = importer.run(path)

    assert result.kind == ChartKind.IMAGE
    assert np.array_equal(result.pixels, chart.image)


def test_jpg_is_read_with_the_same_size(
    tmp_path: Path, chart: SyntheticChart, importer: ImportChart
) -> None:
    path = save_image(chart, tmp_path / "GRAFICO.JPG")

    result = importer.run(path)

    assert (result.height, result.width) == chart.image.shape[:2]
    assert result.pixels.dtype == np.uint8


def test_transparent_png_is_flattened_on_white(
    tmp_path: Path, importer: ImportChart
) -> None:
    path = tmp_path / "transparente.png"
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(path)

    result = importer.run(path)

    assert result.pixels.min() == 255


def test_exif_orientation_is_applied(tmp_path: Path, importer: ImportChart) -> None:
    path = tmp_path / "foto.jpg"
    picture = Image.new("RGB", (30, 10), (200, 0, 0))
    exif = Image.Exif()
    exif[0x0112] = 6
    picture.save(path, exif=exif)

    result = importer.run(path)

    assert (result.width, result.height) == (10, 30)


def test_scanned_pdf_gives_the_picture_at_its_resolution(
    tmp_path: Path, chart: SyntheticChart, importer: ImportChart
) -> None:
    path = save_scanned_pdf(chart, tmp_path / "scan.pdf", dpi=150)

    result = importer.run(path)

    assert result.kind == ChartKind.SCANNED_PDF
    assert result.pixels.shape == chart.image.shape
    assert result.dpi == pytest.approx(150, abs=1)
    assert result.exact is None


def test_vector_pdf_is_drawn_at_200_dpi(
    tmp_path: Path, chart: SyntheticChart, importer: ImportChart
) -> None:
    path = tmp_path / "vetor.pdf"
    save_vector_pdf(chart, path)

    result = importer.run(path)

    assert result.kind == ChartKind.VECTOR_PDF
    assert result.dpi == 200
    with pymupdf.open(path) as document:
        points = document[0].rect.width
    assert result.width == pytest.approx(points * 200 / 72, abs=2)
    assert result.pixels.std() > 0
    assert result.exact is not None
    assert (result.exact.grid.cols, result.exact.grid.rows) == (chart.cols, chart.rows)


def test_blank_pages_cannot_be_joined_but_the_first_can_be_kept(
    tmp_path: Path, importer: ImportChart
) -> None:
    path = tmp_path / "duas.pdf"
    document = pymupdf.open()
    document.new_page()
    document.new_page()
    document.save(path)
    document.close()

    with pytest.raises(PagesNotJoinedError):
        importer.run(path)
    assert importer.run(path, first_page_only=True).page_count == 2


def test_unknown_extension_is_unsupported(
    tmp_path: Path, importer: ImportChart
) -> None:
    path = tmp_path / "grafico.xyz"
    path.write_bytes(b"x")

    with pytest.raises(UnsupportedFormatError):
        importer.run(path)


@pytest.mark.parametrize("name", ["falso.pdf", "falso.png", "falso.jpg"])
def test_damaged_files_are_unreadable(
    tmp_path: Path, importer: ImportChart, name: str
) -> None:
    path = tmp_path / name
    path.write_bytes(b"this is not a chart")

    with pytest.raises(UnreadableFileError):
        importer.run(path)


def test_empty_and_missing_files_are_unreadable(
    tmp_path: Path, importer: ImportChart
) -> None:
    empty = tmp_path / "vazio.pdf"
    empty.write_bytes(b"")

    with pytest.raises(UnreadableFileError):
        importer.run(empty)
    with pytest.raises(UnreadableFileError):
        importer.run(tmp_path / "nao-existe.png")


def test_password_protected_pdf_is_unreadable(
    tmp_path: Path, importer: ImportChart
) -> None:
    path = tmp_path / "protegido.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(
        path, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b"
    )
    document.close()

    with pytest.raises(UnreadableFileError):
        importer.run(path)
