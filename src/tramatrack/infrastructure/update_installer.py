"""Downloads the installer of a new version, checks it and opens it."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request

from tramatrack.application.ports import (
    InstallerFile,
    InstallerOpenError,
    UnsafeInstallerError,
    UpdateDownloadError,
)
from tramatrack.infrastructure.github_releases import UrlOpener, open_https

FOLDER_PREFIX = "tramatrack-atualizacao-"
CHUNK = 256 * 1024

Launcher = Callable[[Sequence[str], Path, Mapping[str, str]], object]
"""Starts a program, given its command line, folder and environment."""


def running_installed_on_windows() -> bool:
    """Whether this is the packaged app on Windows, not the source code."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def _start(
    command: Sequence[str], folder: Path, environment: Mapping[str, str]
) -> None:
    subprocess.Popen(command, cwd=folder, env=environment, close_fds=True)


class WindowsUpdateInstaller:
    """Implements UpdateInstaller with a file in the temporary folder."""

    def __init__(
        self,
        open_url: UrlOpener = open_https,
        temporary: Path | None = None,
        can_install: bool | None = None,
        launch: Launcher = _start,
    ) -> None:
        """Build the installer.

        Args:
            open_url: Opens an address. Tests pass one without network.
            temporary: Where to download. Defaults to the system's folder.
            can_install: Whether an installer may be opened. Defaults to the
                packaged app on Windows only.
            launch: Starts the installer. Tests pass one that starts nothing.
        """
        self._open_url = open_url
        self._temporary = temporary or Path(tempfile.gettempdir())
        self._can_install = (
            running_installed_on_windows() if can_install is None else can_install
        )
        self._launch = launch

    @property
    def can_install(self) -> bool:
        """Whether this app was installed by an installer it can open."""
        return self._can_install

    def download(
        self, installer: InstallerFile, on_progress: Callable[[int], None]
    ) -> Path:
        """Download an installer and check that it is the published file.

        Args:
            installer: What to download.
            on_progress: Called with the percent downloaded so far.

        Returns:
            Where the checked file is, in a new temporary folder.

        Raises:
            UpdateDownloadError: If the download failed.
            UnsafeInstallerError: If the file cannot be trusted. It is deleted.
        """
        if not installer.sha256:
            msg = f"No digest was published for {installer.name}"
            raise UnsafeInstallerError(msg)
        # Installers of earlier updates are of no use any more.
        for old in self._temporary.glob(f"{FOLDER_PREFIX}*"):
            shutil.rmtree(old, ignore_errors=True)
        try:
            folder = Path(tempfile.mkdtemp(prefix=FOLDER_PREFIX, dir=self._temporary))
        except OSError as error:
            raise UpdateDownloadError(str(error)) from error
        path = folder / installer.name
        try:
            self._fetch(installer, path, on_progress)
            _check(path, installer)
        except (OSError, HTTPException, ValueError) as error:
            shutil.rmtree(folder, ignore_errors=True)
            raise UpdateDownloadError(str(error)) from error
        except UnsafeInstallerError:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return path

    def open(self, path: Path, installer: InstallerFile) -> None:
        """Check a downloaded installer again and open it.

        Args:
            path: The downloaded file.
            installer: What was downloaded.

        Raises:
            UnsafeInstallerError: If the file is no longer the published one.
            InstallerOpenError: If the system did not open it, or the app is
                not one that an installer can update.
        """
        if not self._can_install:
            msg = "Only the installed app on Windows can be updated"
            raise InstallerOpenError(msg)
        # The installer opens the new version of the app at the end, which must
        # not take the variables PyInstaller set for this one.
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.upper().startswith(("_PYI", "_MEI"))
        }
        try:
            _check(path, installer)
            # Out of the program folder, which the installer replaces.
            self._launch([str(path)], path.parent, environment)
        except OSError as error:
            raise InstallerOpenError(str(error)) from error

    def _fetch(
        self,
        installer: InstallerFile,
        path: Path,
        on_progress: Callable[[int], None],
    ) -> None:
        request = Request(installer.url, headers={"User-Agent": "TramaTrack"})
        received, shown = 0, -1
        with self._open_url(request) as answer, path.open("xb") as file:
            while chunk := answer.read(CHUNK):
                file.write(chunk)
                received += len(chunk)
                if not installer.size:
                    continue
                if received > installer.size:
                    msg = f"{installer.name} is larger than published"
                    raise UnsafeInstallerError(msg)
                percent = received * 100 // installer.size
                if percent != shown:
                    shown = percent
                    on_progress(percent)
        if received < installer.size:
            msg = "The connection ended before the file did"
            raise OSError(msg)


def _check(path: Path, installer: InstallerFile) -> None:
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    if digest != installer.sha256:
        msg = f"{installer.name} is not the published file"
        raise UnsafeInstallerError(msg)
