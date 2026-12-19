"""Use cases to create, rename, duplicate and delete projects (RF01)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime

from tramatrack.application.ports import ProjectFiles, ProjectRepository
from tramatrack.domain.project import Project, clean_name, copy_name


class ProjectNotFoundError(LookupError):
    """There is no project with the given identifier."""


class ProjectInTrashError(RuntimeError):
    """The project is in the trash and must be restored first."""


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
    ) -> None:
        """Build the use cases.

        Args:
            repository: Where projects are saved.
            files: Local copies of the chart files.
            clock: Source of the current moment.
        """
        self._repository = repository
        self._files = files
        self._clock = clock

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

    def duplicate(self, project_id: int) -> Project:
        """Duplicate a project, with its data and chart files.

        The copy is named after the original, as in "Enfeite (cópia)".

        Args:
            project_id: Identifier of the project to copy.

        Returns:
            The copy.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._outside_trash(project_id)
        name = copy_name(project.name, self._repository.names_outside_trash())
        copy = self._repository.duplicate(project_id, name, self._clock())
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

    def _outside_trash(self, project_id: int) -> Project:
        project = self._repository.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if project.in_trash:
            msg = f"project {project_id} is in the trash"
            raise ProjectInTrashError(msg)
        return project
