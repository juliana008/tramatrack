"""Use cases to create, rename, duplicate and delete projects (RF01, RF50)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime

from tramatrack.application.ports import (
    PhotoFiles,
    PhotoRepository,
    ProjectFiles,
    ProjectRepository,
)
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.project import (
    TRASH_DAYS,
    Project,
    ProjectStatus,
    clean_credit,
    clean_name,
    copy_name,
    days_in_trash,
    matches_search,
    trash_expired,
)


class ProjectNotFoundError(LookupError):
    """There is no project with the given identifier."""


class ProjectInTrashError(RuntimeError):
    """The project is in the trash and must be restored first."""


class ProjectNotInTrashError(RuntimeError):
    """Only a project in the trash can be deleted for good."""


@dataclass(frozen=True)
class TrashedProject:
    """What a row of the trash shows.

    Attributes:
        project: The project.
        percent_done: Share of the chart already stitched, from 0 to 100.
        days_in_trash: Full days since the project went to the trash.
        photos: How many photos are deleted with it.
    """

    project: Project
    percent_done: int
    days_in_trash: int
    photos: int = 0

    @property
    def days_left(self) -> int:
        """Days until the project is deleted for good."""
        return max(0, TRASH_DAYS - self.days_in_trash)


@dataclass(frozen=True)
class ProjectSummary:
    """What a card of the project list shows.

    Attributes:
        project: The project.
        percent_done: Share of the chart already stitched, from 0 to 100.
            0 when the project has no chart or nothing is done.
    """

    project: Project
    percent_done: int = 0

    @property
    def status(self) -> ProjectStatus:
        """Situation shown to the person: a finished chart is completed."""
        if self.percent_done >= FULL_PERCENT:
            return ProjectStatus.COMPLETED
        return self.project.status


FULL_PERCENT = 100


def utc_now() -> datetime:
    """Return the current moment in UTC."""
    return datetime.now(UTC)


class ManageProjects:
    """Create, rename, duplicate and delete projects."""

    def __init__(
        self,
        repository: ProjectRepository,
        files: ProjectFiles,
        clock: Callable[[], datetime] = utc_now,
        percent_of: Callable[[int], int] | None = None,
        photos: PhotoRepository | None = None,
        photo_files: PhotoFiles | None = None,
    ) -> None:
        """Build the use cases.

        Args:
            repository: Where projects are saved.
            files: Local copies of the chart files.
            clock: Source of the current moment.
            percent_of: Gives the whole percent done of a project by its
                identifier. None means no progress data, so always 0.
            photos: Where the photos are recorded, to count them in the trash.
            photo_files: Local copies of the photos, deleted with the project.
        """
        self._repository = repository
        self._files = files
        self._clock = clock
        self._percent_of = percent_of
        self._photos = photos
        self._photo_files = photo_files

    def create(self, name: str) -> Project:
        """Create a project.

        Args:
            name: Name typed by the person.

        Returns:
            The new project.

        Raises:
            InvalidProjectNameError: If the name is empty.
        """
        return self._repository.add(clean_name(name), self._clock())

    def rename(self, project_id: int, name: str) -> Project:
        """Rename a project.

        Args:
            project_id: Identifier of the project.
            name: New name typed by the person.

        Returns:
            The project with its new name.

        Raises:
            InvalidProjectNameError: If the name is empty.
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        cleaned = clean_name(name)
        self._repository.rename(project_id, cleaned)
        return replace(project, name=cleaned)

    def duplicate(self, project_id: int, keep_progress: bool = False) -> Project:
        """Duplicate a project, with its data and chart files.

        The copy is named after the original, as in "Enfeite (cópia)".

        Args:
            project_id: Identifier of the project to copy.
            keep_progress: Whether the copy starts with the stitches done.

        Returns:
            The copy.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        name = copy_name(project.name, self._repository.names_outside_trash())
        copy = self._repository.duplicate(
            project_id, name, self._clock(), keep_progress
        )
        try:
            self._files.copy(project_id, copy.id)
        except BaseException:
            self._files.remove(copy.id)
            self._repository.remove(copy.id)
            raise
        return copy

    def delete(self, project_id: int) -> None:
        """Move a project to the trash. Its data and files are kept.

        Args:
            project_id: Identifier of the project.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is already in the trash.
        """
        self._outside_trash(project_id)
        self._repository.move_to_trash(project_id, self._clock())

    def restore(self, project_id: int) -> None:
        """Take a project out of the trash.

        Args:
            project_id: Identifier of the project.

        Raises:
            ProjectNotFoundError: If the project does not exist.
        """
        if self._repository.get(project_id) is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        self._repository.restore_from_trash(project_id)

    def undo_restore(self, project_id: int, trashed_at: datetime) -> None:
        """Put a restored project back in the trash, keeping its old date.

        Args:
            project_id: Identifier of the project.
            trashed_at: When it had gone to the trash before being restored.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is already in the trash.
        """
        self._outside_trash(project_id)
        self._repository.move_to_trash(project_id, trashed_at)

    def list_trash(self) -> list[TrashedProject]:
        """List the projects in the trash, the last deleted first."""
        now = self._clock()
        return [
            TrashedProject(
                project,
                self._percent(project.id),
                days_in_trash(project.trashed_at, now),
                0 if self._photos is None else len(self._photos.of_project(project.id)),
            )
            for project in self._repository.list_trashed()
            if project.trashed_at is not None
        ]

    def delete_forever(self, project_id: int) -> None:
        """Delete a project of the trash for good, with its data and files.

        Args:
            project_id: Identifier of the project.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectNotInTrashError: If the project is not in the trash.
            OSError: If its files cannot be removed; the project stays.
        """
        project = self._repository.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if not project.in_trash:
            msg = f"project {project_id} is not in the trash"
            raise ProjectNotInTrashError(msg)
        self._erase(project_id)

    def empty_trash(self) -> int:
        """Delete for good every project in the trash.

        Returns:
            How many projects could not be deleted and stay in the trash.
        """
        return self._erase_all(self._repository.list_trashed())

    def purge_expired(self) -> int:
        """Delete for good the projects in the trash for TRASH_DAYS or more.

        A project whose files cannot be removed stays for the next time.

        Returns:
            How many expired projects could not be deleted.
        """
        now = self._clock()
        return self._erase_all(
            [
                project
                for project in self._repository.list_trashed()
                if project.trashed_at is not None
                and trash_expired(project.trashed_at, now)
            ]
        )

    def _erase_all(self, projects: list[Project]) -> int:
        failed = 0
        for project in projects:
            try:
                self._erase(project.id)
            except OSError:
                failed += 1
        return failed

    def _erase(self, project_id: int) -> None:
        # Files first: if they cannot be removed, the project is still listed
        # and the deletion can be tried again.
        if self._photo_files is not None:
            self._photo_files.remove(project_id)
        self._files.remove(project_id)
        self._repository.remove(project_id)

    def discard_duplicate(self, copy_id: int) -> None:
        """Delete a copy for good, with its files (undo of "Duplicar").

        Args:
            copy_id: Identifier of the copy.

        Raises:
            ProjectNotFoundError: If the project does not exist.
        """
        if self._repository.get(copy_id) is None:
            msg = f"no project with id {copy_id}"
            raise ProjectNotFoundError(msg)
        self._erase(copy_id)

    def open(self, project_id: int) -> Project:
        """Record that a project was opened now.

        Args:
            project_id: Identifier of the project.

        Returns:
            The project with its new last access.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        now = self._clock()
        self._repository.record_access(project_id, now)
        return replace(project, last_accessed_at=now)

    def list_projects(
        self,
        folder_id: int | None = None,
        search: str = "",
        status: ProjectStatus | None = None,
        folder_names: Mapping[int, str] | None = None,
    ) -> list[ProjectSummary]:
        """List the projects outside the trash, last access first.

        Args:
            folder_id: Only the projects of this folder, or None for all.
            search: Only the projects whose name, or folder name, contains
                this text, ignoring case and accents. Empty keeps all.
            status: Only the projects in this situation, or None for all.
            folder_names: Name of each folder by identifier, so that the
                search also looks at the folder name.

        Returns:
            One summary per project, most recently accessed first.
        """
        names = folder_names or {}
        summaries = [
            ProjectSummary(project, self._percent(project.id))
            for project in self._repository.list_outside_trash(folder_id)
        ]
        return [
            summary
            for summary in summaries
            if (status is None or summary.status == status)
            and matches_search(
                search,
                summary.project.name,
                names.get(summary.project.folder_id, "")
                if summary.project.folder_id is not None
                else "",
            )
        ]

    def _percent(self, project_id: int) -> int:
        return 0 if self._percent_of is None else self._percent_of(project_id)

    def set_designer(self, project_id: int, name: str, source: str) -> Project:
        """Save who designed the chart and where it came from.

        Args:
            project_id: Identifier of the project.
            name: Designer name typed by the person. May be empty.
            source: Source typed by the person. May be empty.

        Returns:
            The project with its new credit.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        credit = clean_credit(name, source)
        self._repository.set_designer(project_id, credit)
        return replace(project, designer=credit)

    def set_fabric_setup(self, project_id: int, setup: FabricSetup | None) -> Project:
        """Save the fabric and strands of a project.

        Args:
            project_id: Identifier of the project.
            setup: Fabric and strands, or None to follow the default.

        Returns:
            The project with its new setup.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        self._repository.set_fabric_setup(project_id, setup)
        return replace(project, fabric_setup=setup)

    def pause(self, project_id: int) -> None:
        """Mark a project as paused.

        Args:
            project_id: Identifier of the project.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        self._set_status(project_id, ProjectStatus.PAUSED)

    def resume(self, project_id: int) -> None:
        """Mark a paused project as in progress again.

        Args:
            project_id: Identifier of the project.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        self._set_status(project_id, ProjectStatus.IN_PROGRESS)

    def _set_status(self, project_id: int, status: ProjectStatus) -> None:
        self._outside_trash(project_id)
        self._repository.set_status(project_id, status)

    def _outside_trash(self, project_id: int) -> Project:
        project = self._repository.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if project.in_trash:
            msg = f"project {project_id} is in the trash"
            raise ProjectInTrashError(msg)
        return project
