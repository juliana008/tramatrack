from pathlib import Path

import pytest
from check_chart_files import is_blocked, main

PDF = b"%PDF-1.7\n%synthetic\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
TIFF_LE = b"II*\x00\x08\x00\x00\x00"
TIFF_BE = b"MM\x00*\x00\x00\x00\x08"
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 "
BMP = b"BM\x3a\x00\x00\x00\x00\x00\x00\x00\x36\x00"


@pytest.fixture(autouse=True)
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def write(name: str, data: bytes) -> str:
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return name


@pytest.mark.parametrize(
    "name",
    [
        "chart.pdf",
        "src/tramatrack/page.png",
        "tests/page.jpg",
        "docs/photo.jpeg",
        "scan.tif",
        "scan.tiff",
        "old.bmp",
        "web.webp",
    ],
)
def test_blocks_extension_outside_allowed_folders(name: str) -> None:
    assert is_blocked(write(name, b"not really an image"))


def test_blocks_extension_in_any_case() -> None:
    assert is_blocked(write("Chart.PDF", b""))
    assert is_blocked(write("Page.Png", b""))


@pytest.mark.parametrize("data", [PDF, PNG, JPEG, TIFF_LE, TIFF_BE, WEBP, BMP])
def test_blocks_content_with_innocent_extension(data: bytes) -> None:
    assert is_blocked(write("renamed.dat", data))


def test_blocks_extension_of_missing_file() -> None:
    assert is_blocked("gone/chart.pdf")


@pytest.mark.parametrize(
    "name",
    [
        "tests/fixtures/synthetic/chart.pdf",
        "tests/fixtures/synthetic/pdf/nested/chart.pdf",
        "assets/icon/tramatrack.png",
        "docs/img/screen.png",
        "docs/img/steps/step1.jpg",
    ],
)
def test_allows_allowed_folders(name: str) -> None:
    assert not is_blocked(write(name, PDF))


def test_handles_windows_separators() -> None:
    write("tests/fixtures/synthetic/chart.pdf", PDF)
    write("src/chart.pdf", PDF)
    assert not is_blocked("tests\\fixtures\\synthetic\\chart.pdf")
    assert is_blocked("src\\chart.pdf")


def test_does_not_allow_escaping_allowed_folder() -> None:
    write("chart.pdf", PDF)
    assert is_blocked("tests/fixtures/synthetic/../../../chart.pdf")


@pytest.mark.parametrize(
    "name",
    [
        "tests/fixtures/chart.pdf",
        "tests/fixtures/real/chart.pdf",
        "tests/fixtures/synthetic_real/chart.pdf",
    ],
)
def test_blocks_fixtures_outside_synthetic_folder(name: str) -> None:
    assert is_blocked(write(name, PDF))


def test_does_not_allow_similar_folder_names() -> None:
    assert is_blocked(write("docs/images/chart.png", PNG))


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("src/tramatrack/module.py", b'"""Module."""\nX = b"%PDF-1.7"\n'),
        ("README.md", b"# TramaTrack\n"),
        ("notes.txt", b"BMW and BMX are not bitmaps\n"),
        ("empty.cfg", b""),
    ],
)
def test_allows_ordinary_files(name: str, data: bytes) -> None:
    assert not is_blocked(write(name, data))


def test_allows_directories() -> None:
    Path("folder").mkdir()
    assert not is_blocked("folder")


def test_main_returns_zero_when_clean(capsys: pytest.CaptureFixture[str]) -> None:
    write("README.md", b"# TramaTrack\n")
    write("assets/icon/tramatrack.png", PNG)
    assert main(["README.md", "assets/icon/tramatrack.png"]) == 0
    assert capsys.readouterr().out == ""


def test_main_lists_blocked_files(capsys: pytest.CaptureFixture[str]) -> None:
    write("README.md", b"# TramaTrack\n")
    write("chart.pdf", PDF)
    write("renamed.dat", PNG)
    assert main(["README.md", "chart.pdf", "renamed.dat"]) == 1
    out = capsys.readouterr().out
    assert "tests/fixtures/synthetic/, assets/icon/, docs/img/" in out
    assert "  chart.pdf" in out
    assert "  renamed.dat" in out
    assert "README.md" not in out


def test_main_reads_command_line(monkeypatch: pytest.MonkeyPatch) -> None:
    write("chart.pdf", PDF)
    monkeypatch.setattr("sys.argv", ["check_chart_files.py", "chart.pdf"])
    assert main() == 1
