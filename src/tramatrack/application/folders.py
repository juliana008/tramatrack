"""Use cases to organize projects in folders (RF02)."""

from dataclasses import dataclass, replace

from tramatrack.application.ports import FolderRepository, ProjectRepository
from tramatrack.application.projects import ProjectInTrashError, ProjectNotFoundError
from tramatrack.domain.folder import Folder, clean_folder_name
from tramatrack.domain.project import Project


class FolderNotFoundError(LookupError):
    """There is no folder with the given identifier."""


@dataclass(frozen=True)
class FolderCount:
    """A folder and how many projects it holds.

    Attributes:
        folder: The folder.
        projects: Number of its projects that are not in the trash.
    """

    folder: Folder
    projects: int


@dataclass(frozen=True)
class FolderOverview:
    """What the "Pastas" column of the Projetos screen shows.

    Attributes:
        all_projects: Number of projects outside the trash, for "Todos os
            projetos".
        folders: Every folder in the order of the list, with its count.
    """

    all_projects: int
    folders: tuple[FolderCount, ...]


class ManageFolders:
    """Create folders, list them and move projects between them."""

    def __init__(self, folders: FolderRepository, projects: ProjectRepository) -> None:
        """Build the use cases.

        Args:
            folders: Where folders are saved.
            projects: Where projects are saved.
        """
        self._folders = folders
        self._projects = projects

    def create(self, name: str) -> Folder:
        """Create a folder at the end of the list.

        Args:
            name: Name typed by the person.

        Returns:
            The new folder.

        Raises:
            InvalidFolderNameError: If the name is empty.
        """
        return self._folders.add(clean_folder_name(name))

    def overview(self) -> FolderOverview:
        """Return the folders in order, each with its number of projects.

        Projects in the trash are not counted.

        Returns:
            The count of every project and the list of folders.
        """
        counts = self._projects.count_by_folder()
        return FolderOverview(
            all_projects=sum(counts.values()),
            folders=tuple(
                FolderCount(folder, counts.get(folder.id, 0))
                for folder in self._folders.all()
            ),
        )

    def move_project(self, project_id: int, folder_id: int | None) -> Project:
        """Move a project to a folder, or to no folder ("Sem pasta").

        Args:
            project_id: Identifier of the project.
            folder_id: Identifier of the target folder, or None for no folder.

        Returns:
            The project in its new folder.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
            FolderNotFoundError: If the folder does not exist.
        """
        project = self._projects.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if project.in_trash:
            msg = f"project {project_id} is in the trash"
            raise ProjectInTrashError(msg)
        if folder_id is not None and self._folders.get(folder_id) is None:
            msg = f"no folder with id {folder_id}"
            raise FolderNotFoundError(msg)
        self._projects.move_to_folder(project_id, folder_id)
        return replace(project, folder_id=folder_id)
