"""Use cases for finding and installing a newer version of the app."""

from collections.abc import Callable
from pathlib import Path

from tramatrack.application.ports import (
    Release,
    ReleaseSource,
    UpdateInstaller,
)
from tramatrack.domain.version import AppVersion


class ManageUpdates:
    """Find the newest version and install it."""

    def __init__(
        self, installed: str, source: ReleaseSource, installer: UpdateInstaller
    ) -> None:
        """Build the use cases.

        Args:
            installed: Version of the app that is running.
            source: Knows the published versions.
            installer: Downloads and opens the installers.
        """
        self._installed = AppVersion.parse(installed)
        self._source = source
        self._installer = installer

    @property
    def can_install(self) -> bool:
        """Whether the app can install a version, or only show its page."""
        return self._installer.can_install

    def newer(self) -> Release | None:
        """Look for the newest published version. It uses the network.

        Returns:
            The newest one, or None when it is not newer than the app.

        Raises:
            ReleaseCheckError: If the published versions could not be read.
        """
        newest = max(
            self._source.releases(), key=lambda release: release.version, default=None
        )
        if newest is None or newest.version <= self._installed:
            return None
        return newest

    def download(self, release: Release, on_progress: Callable[[int], None]) -> Path:
        """Download the installer of a version and check it.

        Args:
            release: The version.
            on_progress: Called with the percent downloaded so far.

        Returns:
            Where the installer is.

        Raises:
            UpdateDownloadError: If the download failed.
            UnsafeInstallerError: If the file cannot be trusted.
        """
        return self._installer.download(release.installer, on_progress)

    def open_installer(self, release: Release, path: Path) -> None:
        """Open a downloaded installer. The app must close next.

        Args:
            release: The version that was downloaded.
            path: Where its installer is.

        Raises:
            UnsafeInstallerError: If the file changed since the download.
            InstallerOpenError: If the system did not open it.
        """
        self._installer.open(path, release.installer)
