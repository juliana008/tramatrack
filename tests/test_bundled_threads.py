"""Catalogs inside the installed app (ADR 004), with invented threads."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import build_installer
import pymupdf
import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.bundled_threads import (
    FILE_NAME,
    FOLDER,
    BundledThreadRepository,
    bundled_threads_path,
    kept_threads_path,
    read_installed_threads,
    read_threads,
    write_threads,
)
from tramatrack.infrastructure.pdf_thread_table import PdfThreadTableReader
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow

BUNDLED = [
    Thread("DMC", "7", (1, 2, 3), color_name="Inventada"),
    Thread("Anchor", "20", (200, 10, 10), color_name="Açaí", dmc=("7", "8")),
    Thread("Anchor", "3", (4, 5, 6), solid=False),
]


def _pdf(path: Path, brand: str, code: str = "5") -> Path:
    """Draw an invented catalog with one color."""
    document = pymupdf.open()
    document.new_page().insert_text((40, 60), f"Catálogo de meadas {brand}")
    page = document.new_page()
    page.insert_text((45, 40), "Teste — cores lisas sólidas", fontsize=10)
    cells = ((52, "Código", code), (140, "Nome", "Teste"), (300, "Hex", "#102030"))
    for left, heading, value in cells:
        page.insert_text((left, 57), heading, fontsize=7)
        page.insert_text((left, 72), value, fontsize=7)
    document.save(path)
    document.close()
    return path


@pytest.fixture
def saved(tmp_path: Path) -> Iterator[SqliteThreadRepository]:
    with Database.open(tmp_path / "data" / "tramatrack.db") as database:
        yield SqliteThreadRepository(database)


def test_the_file_keeps_everything_about_a_thread(tmp_path: Path) -> None:
    path = tmp_path / "new" / FILE_NAME

    write_threads(path, BUNDLED)

    assert read_threads(path) == BUNDLED


@pytest.mark.parametrize(
    "text", ["", "{}x", "3", "[1]", '[["Anchor", "", [1, 2, 3], true, "", []]]']
)
def test_a_damaged_file_counts_as_no_catalog(tmp_path: Path, text: str) -> None:
    path = tmp_path / FILE_NAME
    path.write_text(text, encoding="utf-8")

    assert read_threads(path) == []


def test_without_the_file_there_is_no_catalog(tmp_path: Path) -> None:
    assert read_threads(None) == []
    assert read_threads(tmp_path / FILE_NAME) == []


def test_the_file_is_looked_for_in_the_installed_app_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert bundled_threads_path() is None

    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    assert bundled_threads_path() == tmp_path / FOLDER / FILE_NAME


def test_bundled_threads_are_listed_in_order_and_not_saved(
    saved: SqliteThreadRepository,
) -> None:
    threads = BundledThreadRepository(saved, BUNDLED)

    assert [item.name for item in threads.list()] == ["Anchor 3", "Anchor 20", "DMC 7"]
    assert saved.list() == []


def test_an_imported_catalog_replaces_the_bundled_one_of_its_brand(
    saved: SqliteThreadRepository, tmp_path: Path
) -> None:
    threads = BundledThreadRepository(saved, BUNDLED)
    catalog = ManageThreadCatalog(PdfThreadTableReader(), threads)

    catalog.import_catalog(_pdf(tmp_path / "a.pdf", "Anchor"))

    assert [item.name for item in threads.list()] == ["Anchor 5", "DMC 7"]


def test_the_threads_screen_opens_with_the_bundled_catalogs(
    qapp: QApplication, saved: SqliteThreadRepository
) -> None:
    threads = BundledThreadRepository(saved, BUNDLED)
    window = MainWindow(
        thread_catalog=ManageThreadCatalog(PdfThreadTableReader(), threads)
    )

    page = window.threads_page

    assert page.table.rowCount() == 2
    assert page.nothing.isHidden()
    assert not page.change_button.isHidden()


def test_the_build_reads_one_catalog_of_each_brand(tmp_path: Path) -> None:
    anchor = _pdf(tmp_path / "a.pdf", "Anchor")
    dmc = _pdf(tmp_path / "d.pdf", "DMC", "9")

    found = build_installer.read_catalogs([anchor, dmc])

    assert [item.name for item in found] == ["Anchor 5", "DMC 9"]
    assert build_installer.read_catalogs([]) == []
    with pytest.raises(ValueError, match="More than one Anchor"):
        build_installer.read_catalogs([anchor, anchor])


def test_the_build_carries_the_catalogs_only_when_given(tmp_path: Path) -> None:
    path = tmp_path / FILE_NAME

    assert "--add-data" not in build_installer.pyinstaller_command()
    command = build_installer.pyinstaller_command(path)

    data = command[command.index("--add-data") + 1]
    assert data == f"{path}{os.pathsep}{FOLDER}"


def test_git_ignores_the_generated_list() -> None:
    root = build_installer.ROOT
    for path in (build_installer.THREADS, root / "src" / FILE_NAME):
        ignored = subprocess.run(
            ["git", "check-ignore", "-q", str(path)], cwd=root, check=False
        )
        assert ignored.returncode == 0


def test_the_catalogs_of_the_earlier_version_are_kept(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert kept_threads_path() is None
    assert read_installed_threads() == []
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "_internal"), raising=False)
    kept = kept_threads_path()
    bundled = bundled_threads_path()
    assert kept == tmp_path / FOLDER / FILE_NAME
    assert bundled is not None

    write_threads(kept, BUNDLED)
    assert read_installed_threads() == BUNDLED

    newer = Thread("Anchor", "21", (9, 9, 9))
    write_threads(bundled, [newer])
    assert read_installed_threads() == [newer, BUNDLED[0]]


def test_the_installer_keeps_the_lists_before_deleting_them() -> None:
    script = build_installer.SCRIPT.read_text(encoding="utf-8")

    assert f"'\\_internal\\{FOLDER}\\{FILE_NAME}'" in script
    assert f"ProgramFolder + '\\{FOLDER}'" in script
    # It runs before [InstallDelete] and can stop the installation.
    assert (
        "KeepThreadLists(ExpandConstant('{app}'))"
        in script.split("function PrepareToInstall")[1]
    )


@pytest.mark.parametrize(
    "options", [[], ["--without-catalogs", "--catalog", "invented.pdf"]]
)
def test_an_installer_without_lists_must_be_asked_for(
    options: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        build_installer.main(options)

    assert "--without-catalogs" in capsys.readouterr().err
