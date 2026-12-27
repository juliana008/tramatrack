"""Use cases to export projects to a .zip backup and to import it (RF49)."""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from tramatrack.application.ports import (
    BackupArchive,
    BackupPhoto,
    BackupStore,
    ChartRepository,
    FolderRepository,
    PhotoFiles,
    PhotoRepository,
    ProgressRepository,
    ProjectBackup,
    ProjectFiles,
    ProjectRepository,
    SessionRepository,
    SpentRepository,
    StashRepository,
    ViewStateRepository,
)
from tramatrack.application.projects import (
    ProjectInTrashError,
    ProjectNotFoundError,
    utc_now,
)
from tramatrack.domain.backup import backup_file_name, imported_name
from tramatrack.domain.project import Project
from tramatrack.domain.stash import Stash

EVERYTHING = "tudo"
"""What the suggested file name says when every project is exported."""


class ManageBackups:
    """Export one project or all of them, and import a backup."""

    def __init__(
        self,
        projects: ProjectRepository,
        folders: FolderRepository,
        charts: ChartRepository,
        progress: ProgressRepository,
        sessions: SessionRepository,
        views: ViewStateRepository,
        stash: StashRepository,
        spent: SpentRepository,
        files: ProjectFiles,
        photos: PhotoRepository,
        photo_files: PhotoFiles,
        store: BackupStore,
        archive: BackupArchive,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        """Build the use cases.

        Args:
            projects: Where projects are saved.
            folders: Where folders are saved, for their names.
            charts: Where the charts are saved.
            progress: Where the stitches done are saved.
            sessions: Where the embroidery sessions are saved.
            views: Where the view states are saved.
            stash: Where the skeins the person has are saved.
            spent: Where the skeins spent on each project are saved.
            files: Local copies of the chart files.
            photos: Where the photos of each project are recorded.
            photo_files: Local copies of the photos.
            store: Adds the imported projects, all or none.
            archive: Writes and reads the backup file.
            clock: Source of the current moment.
        """
        self._projects = projects
        self._folders = folders
        self._charts = charts
        self._progress = progress
        self._sessions = sessions
        self._views = views
        self._stash = stash
        self._spent = spent
        self._files = files
        self._photos = photos
        self._photo_files = photo_files
        self._store = store
        self._archive = archive
        self._clock = clock

    def suggested_name(self, project_id: int | None = None) -> str:
        """Return the file name suggested for a backup made today.

        Args:
            project_id: The project to export, or None for all of them.

        Returns:
            The file name, with the .zip extension.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        label = EVERYTHING if project_id is None else self._outside(project_id).name
        return backup_file_name(label, self._clock().astimezone().date())

    def export_project(self, project_id: int, path: Path) -> bool:
        """Export one project.

        Args:
            project_id: Identifier of the project.
            path: Backup file to write. An existing file is replaced only
                once the new one is complete.

        Returns:
            Whether the backup holds any original chart file.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
            InvalidBackupError: If the project does not fit in a backup.
            OSError: If the file cannot be written.
        """
        return self._export([self._outside(project_id)], path)

    def export_all(self, path: Path) -> bool:
        """Export every project, the ones in the trash included, and the stash.

        Args:
            path: Backup file to write, as in export_project.

        Returns:
            Whether the backup holds any original chart file.

        Raises:
            InvalidBackupError: If the projects do not fit in a backup.
            OSError: If the file cannot be written.
        """
        projects = [
            *self._projects.list_outside_trash(),
            *self._projects.list_trashed(),
        ]
        return self._export(projects, path, self._stash.load())

    def import_backup(self, path: Path) -> int:
        """Add every project of a backup as a new project, or none of them.

        The skeins of the backup are added only for the colors that have none
        here.

        Nothing that already exists is changed. The projects go to no folder,
        and the ones that were in the trash go to the trash as of now.

        Args:
            path: The backup file.

        Returns:
            How many projects were added.

        Raises:
            InvalidBackupError: If the file is not a whole, valid backup.
            BackupTooNewError: If a newer version of the application made it.
            OSError: If the chart files cannot be saved.
        """
        with self._archive.read(path) as contents:
            taken = self._projects.names_outside_trash() | {
                project.name for project in self._projects.list_trashed()
            }
            renamed: list[ProjectBackup] = []
            for backup in contents.projects:
                name = imported_name(backup.name, taken)
                taken.add(name)
                renamed.append(replace(backup, name=name))
            with (
                self._files.adding() as add_files,
                self._photo_files.adding() as add_photos,
            ):
                self._store.add_all(
                    renamed, self._clock(), add_files, contents.stash, add_photos
                )
            return len(renamed)

    def _export(
        self, projects: Sequence[Project], path: Path, stash: Stash | None = None
    ) -> bool:
        has_files = any(self._files.list(project.id) for project in projects)
        self._archive.write(path, self._collect(projects), stash or {})
        return has_files

    def _collect(self, projects: Sequence[Project]) -> Iterator[ProjectBackup]:
        """Load the projects one by one, so that they are not all in memory."""
        folders = {folder.id: folder.name for folder in self._folders.all()}
        for project in projects:
            yield ProjectBackup(
                name=project.name,
                created_at=project.created_at,
                last_accessed_at=project.last_accessed_at,
                in_trash=project.in_trash,
                status=project.status,
                designer=project.designer,
                folder=(
                    None
                    if project.folder_id is None
                    else folders.get(project.folder_id)
                ),
                chart=self._charts.load(project.id),
                done=self._progress.load(project.id),
                sessions=tuple(self._sessions.list(project.id)),
                view=self._views.load(project.id),
                files=tuple(self._files.list(project.id)),
                fabric_setup=project.fabric_setup,
                spent=tuple(
                    (key, taken)
                    for key, flags in self._spent.load(project.id).items()
                    for taken in flags
                ),
                informed=tuple(sorted(self._spent.informed(project.id))),
                photos=self._photos_of(project.id),
            )

    def _photos_of(self, project_id: int) -> tuple[BackupPhoto, ...]:
        # A copy that is no longer there does not stop the backup.
        return tuple(
            BackupPhoto(file, photo.added_at)
            for photo in self._photos.of_project(project_id)
            if (file := self._photo_files.file(project_id, photo.name)) is not None
        )

    def _outside(self, project_id: int) -> Project:
        project = self._projects.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if project.in_trash:
            msg = f"project {project_id} is in the trash"
            raise ProjectInTrashError(msg)
        return project
