"""Ports: what the use cases need from the outside world (ADR 001)."""

from collections.abc import Collection, Mapping
from datetime import datetime
from pathlib import Path
from typing import Protocol

from tramatrack.domain.folder import Folder
from tramatrack.domain.project import DesignerCredit, Project, ProjectStatus
from tramatrack.domain.session import EmbroiderySession
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.view_state import ViewState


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

    def duplicate(self, source_id: int, name: str, created_at: datetime) -> Project:
        """Save a new project with a copy of the data of another one.

        The copy is in the same folder as the source project.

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

    def remove(self, folder_id: int) -> None:
        """Delete a folder. Its projects stay, in no folder.

        Args:
            folder_id: Identifier of the folder.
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
