"""Projects saved in the SQLite database (ADR 002)."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from tramatrack.domain.project import Project
from tramatrack.infrastructure.sqlite_database import Database

COLUMNS = "id, name, created_at, trashed_at"


def _to_text(moment: datetime) -> str:
    return moment.isoformat()


def _to_project(row: Sequence[Any]) -> Project:
    project_id, name, created_at, trashed_at = row
    return Project(
        id=int(project_id),
        name=str(name),
        created_at=datetime.fromisoformat(created_at),
        trashed_at=None if trashed_at is None else datetime.fromisoformat(trashed_at),
    )


class SqliteProjectRepository:
    """ProjectRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the project table.
        """
        self._database = database

    def add(self, name: str, created_at: datetime) -> Project:
        """Save a new project.

        Args:
            name: Clean name of the project.
            created_at: When the project was created.

        Returns:
            The saved project, with its identifier.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"INSERT INTO project (name, created_at) VALUES (?, ?) "
                f"RETURNING {COLUMNS}",
                (name, _to_text(created_at)),
            ).fetchone()
        return _to_project(row)

    def get(self, project_id: int) -> Project | None:
        """Return a project, in the trash or not.

        Args:
            project_id: Identifier of the project.

        Returns:
            The project, or None if there is none with this identifier.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"SELECT {COLUMNS} FROM project WHERE id = ?", (project_id,)
            ).fetchone()
        return None if row is None else _to_project(row)

    def names_outside_trash(self) -> set[str]:
        """Return the names of the projects that are not in the trash."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT name FROM project WHERE trashed_at IS NULL"
            ).fetchall()
        return {str(name) for (name,) in rows}

    def rename(self, project_id: int, name: str) -> None:
        """Change the name of a project.

        Args:
            project_id: Identifier of the project.
            name: Clean new name.
        """
        with self._database.transaction() as conn:
            conn.execute("UPDATE project SET name = ? WHERE id = ?", (name, project_id))

    def duplicate(self, source_id: int, name: str, created_at: datetime) -> Project:
        """Save a new project with a copy of the data of another one.

        The copy is never in the trash. Tables added for later requirements
        must copy their rows for the project here, in the same transaction.

        Args:
            source_id: Identifier of the project to copy.
            name: Name of the copy.
            created_at: When the copy was created.

        Returns:
            The copy, with its own identifier.

        Raises:
            LookupError: If the source project does not exist.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"INSERT INTO project (name, created_at) "
                f"SELECT ?, ? FROM project WHERE id = ? "
                f"RETURNING {COLUMNS}",
                (name, _to_text(created_at), source_id),
            ).fetchone()
            if row is None:
                msg = f"no project with id {source_id}"
                raise LookupError(msg)
        return _to_project(row)

    def move_to_trash(self, project_id: int, trashed_at: datetime) -> None:
        """Mark a project as being in the trash since a given moment.

        Args:
            project_id: Identifier of the project.
            trashed_at: When the project went to the trash.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET trashed_at = ? WHERE id = ?",
                (_to_text(trashed_at), project_id),
            )

    def remove(self, project_id: int) -> None:
        """Delete a project for good.

        Args:
            project_id: Identifier of the project.
        """
        with self._database.transaction() as conn:
            conn.execute("DELETE FROM project WHERE id = ?", (project_id,))
