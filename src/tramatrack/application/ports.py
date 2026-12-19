"""Ports: what the use cases need from the outside world (ADR 001)."""

from datetime import datetime
from typing import Protocol

from tramatrack.domain.project import Project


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

    def duplicate(self, source_id: int, name: str, created_at: datetime) -> Project:
        """Save a new project with a copy of the data of another one.

        Args:
            source_id: Identifier of the project to copy.
            name: Name of the copy.
            created_at: When the copy was created.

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

    def remove(self, project_id: int) -> None:
        """Delete a project for good.

        Args:
            project_id: Identifier of the project.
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

    def remove(self, project_id: int) -> None:
        """Delete the chart files of a project, if there are any.

        Args:
            project_id: Project whose files are deleted.
        """
        ...
