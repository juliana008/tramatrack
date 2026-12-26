"""Build the Windows installer of TramaTrack (ADR 005).

PyInstaller puts the application and Python in one folder, and Inno Setup
packs that folder into an installer. The application icon is drawn here from
the logo, so no image lives in the repository. Everything is written under
build/ and dist/, which git ignores.

Run it on Windows with: pip install -e ".[build]" and then
python scripts/build_installer.py
"""

import io
import os
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Mapping
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QGuiApplication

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


def pyinstaller_command() -> list[str]:
    """Return the command that builds the application folder.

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


def main() -> None:
    """Build the application folder and then the installer."""
    if sys.platform != "win32":
        raise SystemExit("The installer is built on Windows only.")
    # Fail before the slow build when Inno Setup is missing.
    compiler = find_compiler(os.environ)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QGuiApplication.instance() or QGuiApplication([])
    write_icon(ICON)
    app.processEvents()
    del os.environ["QT_QPA_PLATFORM"]
    subprocess.run(pyinstaller_command(), check=True, cwd=ROOT)
    remove_unused(APP_FOLDER)
    version = read_version(ROOT / "pyproject.toml")
    subprocess.run(installer_command(compiler, version), check=True, cwd=ROOT)
    installer = INSTALLER_FOLDER / f"{APP_NAME}-{version}-instalador.exe"
    print(f"Installer: {installer}")


if __name__ == "__main__":
    main()
