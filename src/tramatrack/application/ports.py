"""Ports: what the use cases need from the outside world (ADR 001)."""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import IO, Protocol

from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.folder import Folder
from tramatrack.domain.photo import Photo
from tramatrack.domain.project import DesignerCredit, Project, ProjectStatus
from tramatrack.domain.session import EmbroiderySession
from tramatrack.domain.stash import Stash, Stock
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.threads import Thread, ThreadKey
from tramatrack.domain.version import AppVersion
from tramatrack.domain.view_state import ViewState


@dataclass(frozen=True)
class BackupFile:
    """An original chart file, in the data folder or in a backup.

    Attributes:
        name: Name of the file, without folders.
        open: Opens the file to read its bytes.
    """

    name: str
    open: Callable[[], IO[bytes]]


@dataclass(frozen=True)
class BackupPhoto:
    """A photo, in the data folder or in a backup.

    Attributes:
        file: The image file.
        added_at: When it was added to the project.
    """

    file: BackupFile
    added_at: datetime


@dataclass(frozen=True)
class ProjectBackup:
    """Everything a backup keeps of a project (RF49).

    Attributes:
        name: Name of the project.
        created_at: When the project was created.
        last_accessed_at: When it was last opened, or None if it never was.
        in_trash: Whether it is in the trash.
        status: Situation of the project.
        designer: Credit of the chart designer.
        folder: Name of its folder, or None when it is in no folder.
        chart: Its chart, or None when it has none.
        done: Stitches done, as (row, col) pairs counted from 0.
        sessions: Embroidery sessions, oldest first.
        view: Where the person left the chart, or None.
        files: Original chart files.
        fabric_setup: Fabric and strands, or None when never chosen.
        spent: Thread of each skein spent, oldest first, and whether it was
            taken from the stash.
        informed: Threads whose skeins spent the person confirmed.
        photos: Photos of the embroidery.
    """

    name: str
    created_at: datetime
    last_accessed_at: datetime | None
    in_trash: bool
    status: ProjectStatus
    designer: DesignerCredit
    folder: str | None
    chart: StitchChart | None
    done: frozenset[tuple[int, int]]
    sessions: tuple[EmbroiderySession, ...]
    view: ViewState | None
    files: tuple[BackupFile, ...]
    fabric_setup: FabricSetup | None = None
    spent: tuple[tuple[ThreadKey, bool], ...] = ()
    informed: tuple[ThreadKey, ...] = ()
    photos: tuple[BackupPhoto, ...] = ()


@dataclass(frozen=True)
class BackupContents:
    """Everything a backup file holds.

    Attributes:
        projects: The projects.
        stash: The skeins the person has; empty in the backup of one project.
    """

    projects: Sequence[ProjectBackup]
    stash: Stash


class InvalidBackupError(Exception):
    """The file is not a backup, is damaged or goes over the limits."""


class BackupTooNewError(Exception):
    """The backup was made by a newer version of the application."""


class ProjectRepository(Protocol):
    """Where projects are saved. Each method is one transaction."""

    def add(self, name: str, created_at: datetime) -> Project:
        """Save a new project.

        Args:
            name: Clean name of the project.
            created_at: When the project was created.

        Returns:
            The saved project, with its identifier.
        """
        ...

    def get(self, project_id: int) -> Project | None:
        """Return a project, in the trash or not.

        Args:
            project_id: Identifier of the project.

        Returns:
            The project, or None if there is none with this identifier.
        """
        ...

    def names_outside_trash(self) -> set[str]:
        """Return the names of the projects that are not in the trash."""
        ...

    def rename(self, project_id: int, name: str) -> None:
        """Change the name of a project.

        Args:
            project_id: Identifier of the project.
            name: Clean new name.
        """
        ...

    def move_to_folder(self, project_id: int, folder_id: int | None) -> None:
        """Put a project in a folder, or take it out of any folder.

        Args:
            project_id: Identifier of the project.
            folder_id: Identifier of an existing folder, or None for no folder.
        """
        ...

    def count_by_folder(self) -> Mapping[int | None, int]:
        """Count the projects outside the trash in each folder.

        Returns:
            The number of projects per folder identifier, with None for the
            projects in no folder. Folders without projects are left out.
        """
        ...

    def duplicate(
        self,
        source_id: int,
        name: str,
        created_at: datetime,
        keep_progress: bool = False,
    ) -> Project:
        """Save a new project with a copy of the data of another one.

        The copy is in the same folder as the source project.

        Args:
            source_id: Identifier of the project to copy.
            name: Name of the copy.
            created_at: When the copy was created.
            keep_progress: Whether the copy starts with the stitches done.

        Returns:
            The copy, with its own identifier.
        """
        ...

    def move_to_trash(self, project_id: int, trashed_at: datetime) -> None:
        """Mark a project as being in the trash since a given moment.

        Args:
            project_id: Identifier of the project.
            trashed_at: When the project went to the trash.
        """
        ...

    def restore_from_trash(self, project_id: int) -> None:
        """Take a project out of the trash.

        Args:
            project_id: Identifier of the project.
        """
        ...

    def record_access(self, project_id: int, accessed_at: datetime) -> None:
        """Save the moment a project was opened.

        Args:
            project_id: Identifier of the project.
            accessed_at: When the project was opened.
        """
        ...

    def set_status(self, project_id: int, status: ProjectStatus) -> None:
        """Save the situation of a project.

        Args:
            project_id: Identifier of the project.
            status: New situation.
        """
        ...

    def set_fabric_setup(self, project_id: int, setup: FabricSetup | None) -> None:
        """Save the fabric and strands of a project.

        Args:
            project_id: Identifier of the project.
            setup: New setup, or None to follow the default again.
        """
        ...

    def set_designer(self, project_id: int, designer: DesignerCredit) -> None:
        """Save the designer credit of a project.

        Args:
            project_id: Identifier of the project.
            designer: New credit.
        """
        ...

    def list_outside_trash(self, folder_id: int | None = None) -> list[Project]:
        """Return the projects that are not in the trash, last access first.

        A project never opened counts its creation as its last access. Ties
        go to the project created last.

        Args:
            folder_id: Only the projects of this folder, or None for all.

        Returns:
            The projects, most recently accessed first.
        """
        ...

    def list_trashed(self) -> list[Project]:
        """Return the projects in the trash, the last deleted first."""
        ...

    def remove(self, project_id: int) -> None:
        """Delete a project for good.

        Args:
            project_id: Identifier of the project.
        """
        ...


class FolderRepository(Protocol):
    """Where folders are saved. Each method is one transaction."""

    def add(self, name: str) -> Folder:
        """Save a new folder at the end of the list.

        Args:
            name: Clean name of the folder.

        Returns:
            The saved folder, with its identifier and position.
        """
        ...

    def get(self, folder_id: int) -> Folder | None:
        """Return a folder.

        Args:
            folder_id: Identifier of the folder.

        Returns:
            The folder, or None if there is none with this identifier.
        """
        ...

    def all(self) -> list[Folder]:
        """Return every folder, in the order of the list."""
        ...

    def rename(self, folder_id: int, name: str) -> None:
        """Change the name of a folder.

        Args:
            folder_id: Identifier of the folder.
            name: Clean new name.
        """
        ...

    def remove(self, folder_id: int) -> tuple[int, ...]:
        """Delete a folder. Its projects stay, in no folder.

        Args:
            folder_id: Identifier of the folder.

        Returns:
            The identifiers of the projects that were in the folder, the ones
            in the trash included.
        """
        ...

    def restore(self, folder: Folder, project_ids: tuple[int, ...]) -> None:
        """Save a removed folder again and put its projects back.

        A project that no longer exists, or that has been moved to another
        folder since, is left alone. When a folder with the same name was
        created in the meantime, the projects go to that one.

        Args:
            folder: The folder as it was before being removed.
            project_ids: The projects that were in it.
        """
        ...


class ProjectFiles(Protocol):
    """Local copies of the chart files of each project (ADR 002)."""

    def copy(self, source_id: int, target_id: int) -> None:
        """Copy the chart files of one project to another.

        Args:
            source_id: Project whose files are copied.
            target_id: Project that receives the copies.
        """
        ...

    def store(self, project_id: int, source: Path) -> Path:
        """Keep a copy of a chart file in the folder of a project.

        The original file is left where it is. A file with the same name is
        not overwritten: the copy gets a numbered name.

        Args:
            project_id: Project that owns the copy.
            source: The file chosen by the person.

        Returns:
            Where the copy is.
        """
        ...

    def remove(self, project_id: int) -> None:
        """Delete the chart files of a project, if there are any.

        Args:
            project_id: Project whose files are deleted.
        """
        ...

    def list(self, project_id: int) -> list[BackupFile]:
        """Return the chart files of a project, by name.

        Args:
            project_id: Project that owns the files.

        Returns:
            The files; empty when the project has none.
        """
        ...

    def adding(
        self,
    ) -> AbstractContextManager[Callable[[int, Sequence[BackupFile]], None]]:
        """Keep files of a backup only if the whole with block succeeds.

        Returns:
            A context manager that gives a function to save the files of a new
            project, by its identifier.
        """
        ...


class UnreadablePhotoError(Exception):
    """The file is not a whole JPG or PNG image."""


class PhotoFiles(Protocol):
    """Local copies of the photos of each project (ADR 002)."""

    def add(self, project_id: int, source: Path) -> str:
        """Keep a copy of a photo, leaving the original where it is.

        Args:
            project_id: Project that owns the copy.
            source: The file chosen by the person.

        Returns:
            The name of the copy.

        Raises:
            UnreadablePhotoError: If the file is not a JPG or PNG image.
            OSError: If it cannot be copied.
        """
        ...

    def path(self, project_id: int, name: str) -> Path:
        """Return where the copy of a photo is.

        Args:
            project_id: Project that owns the photo.
            name: Name of the copy.

        Returns:
            The path of the file.
        """
        ...

    def file(self, project_id: int, name: str) -> BackupFile | None:
        """Return the copy of a photo to read it.

        Args:
            project_id: Project that owns the photo.
            name: Name of the copy.

        Returns:
            The file, or None when it is not there.
        """
        ...

    def remove_file(self, project_id: int, name: str) -> None:
        """Delete the copy of one photo, if it is there.

        Args:
            project_id: Project that owns the photo.
            name: Name of the copy.
        """
        ...

    def remove(self, project_id: int) -> None:
        """Delete every photo of a project, if there are any.

        Args:
            project_id: Project whose photos are deleted.
        """
        ...

    def adding(
        self,
    ) -> AbstractContextManager[Callable[[int, Sequence[BackupFile]], list[str]]]:
        """Keep photos of a backup only if the whole with block succeeds.

        Returns:
            A context manager that gives a function to save the photos of a new
            project, which returns the names they got.
        """
        ...


class PhotoRepository(Protocol):
    """Record of the photos of each project."""

    def add(self, project_id: int, name: str, added_at: datetime) -> Photo:
        """Record a photo.

        Args:
            project_id: Project that owns it.
            name: Name of its copy.
            added_at: When it was added.

        Returns:
            The new photo.
        """
        ...

    def get(self, photo_id: int) -> Photo | None:
        """Return a photo, or None when there is none with this identifier.

        Args:
            photo_id: Identifier of the photo.
        """
        ...

    def all(self) -> list[Photo]:
        """Return every photo, the newest first."""
        ...

    def of_project(self, project_id: int) -> list[Photo]:
        """Return the photos of a project, the newest first.

        Args:
            project_id: Project that owns them.
        """
        ...

    def remove(self, photo_id: int) -> None:
        """Delete the record of a photo.

        Args:
            photo_id: Identifier of the photo.
        """
        ...


class ChartRepository(Protocol):
    """Where the chart of each project is saved (ADR 003)."""

    def save(self, project_id: int, chart: StitchChart) -> None:
        """Save the chart of a project, replacing any earlier one.

        Args:
            project_id: Identifier of the project.
            chart: The chart to keep.
        """
        ...

    def load(self, project_id: int) -> StitchChart | None:
        """Return the chart saved for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The chart, or None when the project has none.
        """
        ...


class ProgressRepository(Protocol):
    """Where the stitches done of each project are saved."""

    def load(self, project_id: int) -> frozenset[tuple[int, int]]:
        """Return the stitches done in a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The (row, col) pairs, counted from 0; empty when none is done.
        """
        ...

    def apply(
        self,
        project_id: int,
        marked: Collection[tuple[int, int]],
        unmarked: Collection[tuple[int, int]],
    ) -> None:
        """Save a change as one transaction.

        Args:
            project_id: Identifier of the project.
            marked: Stitches that are now done.
            unmarked: Stitches that are no longer done.
        """
        ...


class ViewStateRepository(Protocol):
    """Where the view state of each project is saved."""

    def load(self, project_id: int) -> ViewState | None:
        """Return the view state saved for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The state, or None when none was saved.
        """
        ...

    def save(self, project_id: int, state: ViewState) -> None:
        """Save the view state of a project, replacing the earlier one.

        Args:
            project_id: Identifier of the project.
            state: The state to keep.
        """
        ...


class SessionRepository(Protocol):
    """Where the embroidery sessions of each project are saved."""

    def add(self, project_id: int, session: EmbroiderySession) -> int:
        """Save a new session.

        Args:
            project_id: Identifier of the project.
            session: The session that started.

        Returns:
            The identifier of the session.
        """
        ...

    def update(self, session_id: int, session: EmbroiderySession) -> None:
        """Save the time and the end a session has reached.

        Args:
            session_id: Identifier of the session.
            session: The session as it is now.
        """
        ...

    def list(self, project_id: int) -> list[EmbroiderySession]:
        """Return the sessions of a project, oldest first.

        Args:
            project_id: Identifier of the project.

        Returns:
            The sessions as last saved, with the time not running.
        """
        ...


class BackupStore(Protocol):
    """Where the projects of a backup are added."""

    def add_all(
        self,
        projects: Sequence[ProjectBackup],
        trashed_at: datetime,
        add_files: Callable[[int, Sequence[BackupFile]], None],
        stash: Stash,
        add_photos: Callable[[int, Sequence[BackupFile]], list[str]],
    ) -> None:
        """Add the projects, in no folder, in a single transaction.

        Args:
            projects: The projects, with the names they must have.
            trashed_at: When the projects in the trash went there.
            add_files: Keeps the chart files of a new project. If it fails,
                no project is added.
            stash: Skeins of the backup. A color that already has skeins here
                keeps them.
            add_photos: Keeps the photos of a new project and returns their
                names. If it fails, no project is added.
        """
        ...


class BackupArchive(Protocol):
    """The backup file."""

    def write(
        self, path: Path, projects: Iterable[ProjectBackup], stash: Stash
    ) -> None:
        """Write a backup.

        Args:
            path: Backup file. It is replaced only by a complete backup.
            projects: The projects to export.
            stash: The skeins to export; empty for the backup of one project.

        Raises:
            InvalidBackupError: If the projects do not fit in a backup.
            OSError: If the file cannot be written.
        """
        ...

    def read(self, path: Path) -> AbstractContextManager[BackupContents]:
        """Open a backup and check all of it.

        Args:
            path: Backup file.

        Returns:
            A context manager that gives the projects and the skeins. The files
            of the projects can be opened only inside its with block.

        Raises:
            InvalidBackupError: If the file is not a whole, valid backup.
            BackupTooNewError: If a newer version of the application made it.
        """
        ...


class SettingsRepository(Protocol):
    """Saves the preferences of the person as names and values."""

    def get(self, name: str) -> str | None:
        """Return a preference.

        Args:
            name: Name of the preference.

        Returns:
            Its value, or None when it was never saved.
        """
        ...

    def set(self, name: str, value: str) -> None:
        """Save a preference.

        Args:
            name: Name of the preference.
            value: New value.
        """
        ...


class TextFileWriter(Protocol):
    """Writes a text to a file the person chose."""

    def write(self, path: Path, text: str) -> None:
        """Write the text, replacing the file if it exists.

        Args:
            path: Where to write.
            text: What to write.

        Raises:
            OSError: If the file cannot be written.
        """
        ...


class ThreadCatalogError(Exception):
    """A thread catalog could not be imported."""


class UnreadableCatalogError(ThreadCatalogError):
    """The catalog file is damaged, protected or not what its name says."""


class NoColorChartError(ThreadCatalogError):
    """The catalog file has no thread color chart that can be recognized."""


class CatalogColumnsError(ThreadCatalogError):
    """The catalog table does not have every column it needs."""


class CatalogRowError(ThreadCatalogError):
    """A line of the catalog table has no brand, code or valid color.

    Attributes:
        line: Number of the line in the file, from 1.
    """

    def __init__(self, line: int) -> None:
        """Tell which line is wrong.

        Args:
            line: Number of the line in the file, from 1.
        """
        super().__init__(f"Invalid thread in line {line}")
        self.line = line


class CatalogBrandError(ThreadCatalogError):
    """The catalog file does not say its brand, so the person must."""


UNKNOWN_BRAND = "?"
"""Brand a reader gives to the threads of a file that does not say it."""


class ThreadCatalogReader(Protocol):
    """Reads the threads of a catalog file (RF39)."""

    def read(self, path: Path) -> Sequence[Thread]:
        """Read the color chart of a catalog.

        Args:
            path: The catalog file.

        Returns:
            The threads of the chart, each brand and code only once. Their
            brand is UNKNOWN_BRAND when the file does not say it.

        Raises:
            UnreadableCatalogError: If the file cannot be opened.
            NoColorChartError: If the file has no thread color chart.
            CatalogColumnsError: If a table does not have every column.
            CatalogRowError: If a line of a table is not a valid thread.
        """
        ...


class StashRepository(Protocol):
    """Saves the skeins the person has, apart from the catalog (RF41)."""

    def load(self) -> dict[ThreadKey, Stock]:
        """Return the stock of every color that is not empty."""
        ...

    def save(self, key: ThreadKey, stock: Stock) -> None:
        """Save the stock of one color.

        Args:
            key: The color.
            stock: What the person has of it; an empty one removes the color.
        """
        ...


class SpentRepository(Protocol):
    """Saves the skeins spent on each project (RF56)."""

    def load(self, project_id: int) -> dict[ThreadKey, tuple[bool, ...]]:
        """Return the skeins spent on a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            For each thread, whether each skein was taken from the stash,
            oldest first.
        """
        ...

    def informed(self, project_id: int) -> frozenset[ThreadKey]:
        """Return the threads the person confirmed for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The threads; empty when the project was never confirmed.
        """
        ...

    def save(
        self,
        project_id: int,
        records: Mapping[ThreadKey, tuple[bool, ...]],
        stash: Mapping[ThreadKey, Stock],
        informed: Collection[ThreadKey] | None = None,
    ) -> None:
        """Replace the records of some colors and the stock, all or nothing.

        Args:
            project_id: Identifier of the project.
            records: The records of the colors that change.
            stash: The stock of the colors that change.
            informed: Threads now confirmed, or None to keep what there is.
        """
        ...


class ThreadRepository(Protocol):
    """Gives the threads of the catalogs and saves the imported ones."""

    def replace_brands(self, threads: Sequence[Thread]) -> None:
        """Save a catalog in the place of the current one of the same brands.

        Args:
            threads: The threads, each brand and code only once.
        """
        ...

    def list(self) -> list[Thread]:
        """Return the threads in use, ordered by brand and code."""
        ...


@dataclass(frozen=True)
class InstallerFile:
    """The installer published with a release.

    Attributes:
        name: Name of the file.
        url: Where to download it.
        sha256: Digest the file must have, in lower case, or an empty text
            when none was published.
        size: Size in bytes, or 0 when unknown.
    """

    name: str
    url: str
    sha256: str
    size: int = 0


@dataclass(frozen=True)
class Release:
    """A published version of the app that has an installer.

    Attributes:
        version: The version.
        page_url: Page about the release.
        installer: Its installer.
    """

    version: AppVersion
    page_url: str
    installer: InstallerFile


class ReleaseCheckError(Exception):
    """The published versions could not be read."""


class UpdateDownloadError(Exception):
    """The installer could not be downloaded."""


class UnsafeInstallerError(Exception):
    """The installer has no digest, or is not the file that was published."""


class InstallerOpenError(Exception):
    """The installer could not be opened."""


class ReleaseSource(Protocol):
    """Knows the published versions of the app."""

    def releases(self) -> Sequence[Release]:
        """Return the published versions, test versions included.

        Raises:
            ReleaseCheckError: If they could not be read.
        """
        ...


class UpdateInstaller(Protocol):
    """Downloads installers and opens them."""

    @property
    def can_install(self) -> bool:
        """Whether this app was installed by an installer it can open."""
        ...

    def download(
        self, installer: InstallerFile, on_progress: Callable[[int], None]
    ) -> Path:
        """Download an installer and check that it is the published file.

        Args:
            installer: What to download.
            on_progress: Called with the percent downloaded so far.

        Returns:
            Where the checked file is.

        Raises:
            UpdateDownloadError: If the download failed.
            UnsafeInstallerError: If the file cannot be trusted. It is deleted.
        """
        ...

    def open(self, path: Path, installer: InstallerFile) -> None:
        """Check a downloaded installer again and open it.

        Args:
            path: The downloaded file.
            installer: What was downloaded.

        Raises:
            UnsafeInstallerError: If the file is no longer the published one.
            InstallerOpenError: If the system did not open it.
        """
        ...
