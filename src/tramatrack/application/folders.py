"""Use cases to organize projects in folders (RF02)."""

from dataclasses import dataclass, replace

from tramatrack.application.ports import FolderRepository, ProjectRepository
from tramatrack.application.projects import ProjectInTrashError, ProjectNotFoundError
from tramatrack.domain.folder import (
    Folder,
    check_folder_name_free,
    clean_folder_name,
)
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


@dataclass(frozen=True)
class DeletedFolder:
    """What is needed to bring a deleted folder back.

    Attributes:
        folder: The folder as it was.
        project_ids: The projects that were in it.
    """

    folder: Folder
    project_ids: tuple[int, ...]


class ManageFolders:
    """Create, rename and delete folders and move projects between them."""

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
            DuplicateFolderNameError: If another folder has the same name.
        """
        cleaned = clean_folder_name(name)
        check_folder_name_free(cleaned, (f.name for f in self._folders.all()))
        return self._folders.add(cleaned)

    def rename(self, folder_id: int, name: str) -> Folder:
        """Rename a folder.

        Args:
            folder_id: Identifier of the folder.
            name: New name typed by the person.

        Returns:
            The folder with its new name.

        Raises:
            InvalidFolderNameError: If the name is empty.
            DuplicateFolderNameError: If another folder has the same name.
            FolderNotFoundError: If the folder does not exist.
        """
        folder = self._existing(folder_id)
        cleaned = clean_folder_name(name)
        others = (f.name for f in self._folders.all() if f.id != folder_id)
        check_folder_name_free(cleaned, others)
        self._folders.rename(folder_id, cleaned)
        return replace(folder, name=cleaned)

    def delete(self, folder_id: int) -> DeletedFolder:
        """Delete a folder. Its projects go to no folder ("Sem pasta").

        Projects in the trash that were in the folder also lose it.

        Args:
            folder_id: Identifier of the folder.

        Returns:
            What "Desfazer" needs to bring the folder back.

        Raises:
            FolderNotFoundError: If the folder does not exist.
        """
        folder = self._existing(folder_id)
        return DeletedFolder(folder, self._folders.remove(folder_id))

    def restore(self, deleted: DeletedFolder) -> None:
        """Bring back a deleted folder, with its projects (undo of delete).

        Args:
            deleted: What delete returned.
        """
        self._folders.restore(deleted.folder, deleted.project_ids)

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
        if folder_id is not None:
            self._existing(folder_id)
        self._projects.move_to_folder(project_id, folder_id)
        return replace(project, folder_id=folder_id)

    def _existing(self, folder_id: int) -> Folder:
        folder = self._folders.get(folder_id)
        if folder is None:
            msg = f"no folder with id {folder_id}"
            raise FolderNotFoundError(msg)
        return folder
