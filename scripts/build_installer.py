"""Build the Windows installer of TramaTrack (ADR 005).

PyInstaller puts the application and Python in one folder, and Inno Setup
packs that folder into an installer. The application icon is drawn here from
the logo, so no image lives in the repository. Everything is written under
build/ and dist/, which git ignores.

The published installer carries the thread catalogs, read from the PDFs given
with --catalog. They are never part of the repository (ADR 004). To build
without them, which must be asked for, use --without-catalogs.

Run it on Windows with: pip install -e ".[build]" and then
python scripts/build_installer.py --catalog <PDF> --catalog <PDF>
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Mapping, Sequence
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

from tramatrack.application.ports import ThreadCatalogError
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.bundled_threads import FILE_NAME, FOLDER, write_threads
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.pdf_thread_table import (
    FirstCatalogReader,
    PdfThreadTableReader,
)
from tramatrack.ui.logo import (
    FULL_ICON_SVG,
    ICON_SIZES,
    SMALL_ICON_SVG,
    SMALL_UP_TO,
    logo_pixmap,
)

APP_NAME = "TramaTrack"
ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
ICON = BUILD / "tramatrack.ico"
THREADS = BUILD / FILE_NAME
APP_FOLDER = DIST / APP_NAME
INSTALLER_FOLDER = DIST / "installer"
SCRIPT = ROOT / "packaging" / "tramatrack.iss"

# Installed in some development environments, but not used by the application.
EXCLUDED_MODULES = ("pymupdf4llm", "pymupdf.layout", "tkinter", "pytest", "mypy")

# Data that PyInstaller copies with PyMuPDF and the installer must not carry: the
# layout add-on is not a dependency and has its own license, and mupdf-devel
# holds only C headers and libraries.
UNUSED_FOLDERS = ("_internal/pymupdf/layout", "_internal/pymupdf/mupdf-devel")


def read_version(pyproject: Path) -> str:
    """Return the project version written in pyproject.toml.

    Args:
        pyproject: Path of the pyproject.toml file.

    Returns:
        The version.
    """
    with pyproject.open("rb") as file:
        version = tomllib.load(file)["project"]["version"]
    return str(version)


def write_icon(path: Path) -> None:
    """Draw the logo into a Windows icon with one image for each size.

    Needs a QGuiApplication.

    Args:
        path: Where to write the .ico file.
    """
    images = []
    for size in ICON_SIZES:
        svg = SMALL_ICON_SVG if size <= SMALL_UP_TO else FULL_ICON_SVG
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        logo_pixmap(svg, size).save(buffer, "PNG")
        images.append(Image.open(io.BytesIO(buffer.data().data())))
    path.parent.mkdir(parents=True, exist_ok=True)
    # Pillow drops sizes larger than the first image, so the largest one leads.
    images[-1].save(
        path,
        format="ICO",
        sizes=[(size, size) for size in ICON_SIZES],
        append_images=images[:-1],
    )


def read_catalogs(paths: Sequence[Path]) -> list[Thread]:
    """Read the thread catalogs that go inside the installer.

    Args:
        paths: The PDF of each brand.

    Returns:
        The threads of every catalog.

    Raises:
        ThreadCatalogError: If a file is not a thread catalog.
        ValueError: If two files are of the same brand.
    """
    reader = FirstCatalogReader([PdfThreadTableReader(), PdfThreadCatalogReader()])
    threads: list[Thread] = []
    for path in paths:
        found = reader.read(path)
        if {item.brand for item in found} & {item.brand for item in threads}:
            msg = f"More than one {found[0].brand} catalog"
            raise ValueError(msg)
        threads += found
    return threads


def pyinstaller_command(threads: Path | None = None) -> list[str]:
    """Return the command that builds the application folder.

    Args:
        threads: File with the thread catalogs to include, if any.

    Returns:
        The PyInstaller command line, in one-folder mode and without console.
    """
    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name",
        APP_NAME,
        "--icon",
        str(ICON),
        "--paths",
        str(ROOT / "src"),
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD / "pyinstaller"),
        "--specpath",
        str(BUILD),
    ]
    for module in EXCLUDED_MODULES:
        command += ["--exclude-module", module]
    if threads is not None:
        command += ["--add-data", f"{threads}{os.pathsep}{FOLDER}"]
    command.append(str(ROOT / "src" / "tramatrack" / "__main__.py"))
    return command


def remove_unused(app_folder: Path) -> None:
    """Delete from the built application the folders it does not use.

    Args:
        app_folder: The folder PyInstaller wrote.
    """
    for folder in UNUSED_FOLDERS:
        shutil.rmtree(app_folder / folder, ignore_errors=True)


def find_compiler(environment: Mapping[str, str]) -> Path:
    """Find the Inno Setup command line compiler.

    Args:
        environment: Environment variables. ISCC, when set, is the compiler.

    Returns:
        The path of ISCC.exe.

    Raises:
        FileNotFoundError: If Inno Setup 6 is not installed.
    """
    candidates = [environment.get("ISCC"), shutil.which("ISCC")]
    for variable, folder in (
        ("LOCALAPPDATA", "Programs/Inno Setup 6"),
        ("ProgramFiles(x86)", "Inno Setup 6"),
        ("ProgramFiles", "Inno Setup 6"),
    ):
        if base := environment.get(variable):
            candidates.append(str(Path(base) / folder / "ISCC.exe"))
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    msg = "Inno Setup 6 not found. Install it or set ISCC to the path of ISCC.exe."
    raise FileNotFoundError(msg)


def installer_command(compiler: Path, version: str) -> list[str]:
    """Return the command that packs the application folder into the installer.

    Args:
        compiler: Path of ISCC.exe.
        version: Version of the application.

    Returns:
        The ISCC command line.
    """
    return [
        str(compiler),
        f"/DAppVersion={version}",
        f"/DAppFolder={APP_FOLDER}",
        f"/DIconFile={ICON}",
        f"/DOutputFolder={INSTALLER_FOLDER}",
        str(SCRIPT),
    ]


def main(argv: Sequence[str] | None = None) -> None:
    """Build the application folder and then the installer.

    Args:
        argv: The options. Defaults to the command line arguments.
    """
    parser = argparse.ArgumentParser(description="Build the Windows installer.")
    parser.add_argument(
        "--catalog",
        action="append",
        default=[],
        type=Path,
        metavar="PDF",
        help="thread catalog to include; repeat it for each brand",
    )
    parser.add_argument(
        "--without-catalogs",
        action="store_true",
        help="build an installer without thread catalogs, not to be published",
    )
    options = parser.parse_args(argv)
    if bool(options.catalog) == options.without_catalogs:
        parser.error(
            "give the PDF of each brand with --catalog, or --without-catalogs "
            "to build an installer without thread lists"
        )
    if sys.platform != "win32":
        raise SystemExit("The installer is built on Windows only.")
    # Fail before the slow build when Inno Setup is missing.
    compiler = find_compiler(os.environ)
    # A list left by an earlier build must not go into this one.
    THREADS.unlink(missing_ok=True)
    try:
        threads = read_catalogs(options.catalog)
    except (ThreadCatalogError, ValueError) as error:
        raise SystemExit(f"Thread catalogs: {error}") from error
    if threads:
        write_threads(THREADS, threads)
    for brand in sorted({item.brand for item in threads}):
        print(f"{brand}: {sum(item.brand == brand for item in threads)} threads")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([])
    write_icon(ICON)
    app.processEvents()
    del os.environ["QT_QPA_PLATFORM"]
    command = pyinstaller_command(THREADS if threads else None)
    subprocess.run(command, check=True, cwd=ROOT)
    remove_unused(APP_FOLDER)
    version = read_version(ROOT / "pyproject.toml")
    subprocess.run(installer_command(compiler, version), check=True, cwd=ROOT)
    installer = INSTALLER_FOLDER / f"{APP_NAME}-{version}-instalador.exe"
    if not threads:
        print("WARNING: this installer has NO thread catalogs. Do not publish it.")
    print(f"Installer: {installer}")


if __name__ == "__main__":
    main()
