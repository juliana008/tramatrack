"""Projects saved in the SQLite database (ADR 002)."""

import sqlite3
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.project import DesignerCredit, Project, ProjectStatus
from tramatrack.infrastructure.sqlite_database import Database

COLUMNS = (
    "id, name, created_at, trashed_at, folder_id, last_accessed_at, status, "
    "designer_name, designer_source, fabric_count, strands"
)


def _to_text(moment: datetime) -> str:
    return moment.isoformat()


def _to_moment(text: str | None) -> datetime | None:
    return None if text is None else datetime.fromisoformat(text)


def _to_project(row: Sequence[Any]) -> Project:
    (
        project_id,
        name,
        created_at,
        trashed_at,
        folder_id,
        last_accessed_at,
        status,
        designer_name,
        designer_source,
        fabric_count,
        strands,
    ) = row
    return Project(
        id=int(project_id),
        name=str(name),
        created_at=datetime.fromisoformat(created_at),
        trashed_at=_to_moment(trashed_at),
        folder_id=None if folder_id is None else int(folder_id),
        last_accessed_at=_to_moment(last_accessed_at),
        status=ProjectStatus(status),
        designer=DesignerCredit(str(designer_name), str(designer_source)),
        fabric_setup=(
            None
            if fabric_count is None or strands is None
            else FabricSetup(int(fabric_count), int(strands))
        ),
    )


def _copy_chart(conn: sqlite3.Connection, source_id: int, target_id: int) -> None:
    """Copy the chart rows of one project to another, in the open transaction."""
    conn.execute(
        "INSERT INTO chart SELECT ?, cols, rows, top_left_x, top_left_y, "
        "top_right_x, top_right_y, bottom_right_x, bottom_right_y, "
        "bottom_left_x, bottom_left_y, cells FROM chart WHERE project_id = ?",
        (target_id, source_id),
    )
    conn.execute(
        "INSERT INTO chart_color SELECT ?, position, name, red, green, blue, "
        "symbol, brand, code, fabric, suggested "
        "FROM chart_color WHERE project_id = ?",
        (target_id, source_id),
    )
    conn.execute(
        "INSERT INTO chart_half SELECT ?, row, col, color "
        "FROM chart_half WHERE project_id = ?",
        (target_id, source_id),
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

    def move_to_folder(self, project_id: int, folder_id: int | None) -> None:
        """Put a project in a folder, or take it out of any folder.

        Args:
            project_id: Identifier of the project.
            folder_id: Identifier of an existing folder, or None for no folder.

        Raises:
            sqlite3.IntegrityError: If the folder does not exist.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET folder_id = ? WHERE id = ?", (folder_id, project_id)
            )

    def count_by_folder(self) -> Mapping[int | None, int]:
        """Count the projects outside the trash in each folder.

        Returns:
            The number of projects per folder identifier, with None for the
            projects in no folder. Folders without projects are left out.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT folder_id, count(*) FROM project "
                "WHERE trashed_at IS NULL GROUP BY folder_id"
            ).fetchall()
        return {
            None if folder_id is None else int(folder_id): int(count)
            for folder_id, count in rows
        }

    def duplicate(
        self,
        source_id: int,
        name: str,
        created_at: datetime,
        keep_progress: bool = False,
    ) -> Project:
        """Save a new project with a copy of the data of another one.

        The copy is never in the trash and is in the same folder as the
        source. Tables added for later requirements
        must copy their rows for the project here, in the same transaction.
        The chart of the source, if it has one, is copied too. Its sessions
        are not, and its stitches done only when asked for.

        Args:
            source_id: Identifier of the project to copy.
            name: Name of the copy.
            created_at: When the copy was created.
            keep_progress: Whether the copy starts with the stitches done.

        Returns:
            The copy, with its own identifier.

        Raises:
            LookupError: If the source project does not exist.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"INSERT INTO project "
                f"(name, created_at, folder_id, designer_name, designer_source, "
                f"fabric_count, strands) "
                f"SELECT ?, ?, folder_id, designer_name, designer_source, "
                f"fabric_count, strands "
                f"FROM project WHERE id = ? "
                f"RETURNING {COLUMNS}",
                (name, _to_text(created_at), source_id),
            ).fetchone()
            if row is None:
                msg = f"no project with id {source_id}"
                raise LookupError(msg)
            _copy_chart(conn, source_id, int(row[0]))
            if keep_progress:
                conn.execute(
                    "INSERT INTO stitch_done SELECT ?, row, col "
                    "FROM stitch_done WHERE project_id = ?",
                    (int(row[0]), source_id),
                )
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

    def restore_from_trash(self, project_id: int) -> None:
        """Take a project out of the trash.

        Args:
            project_id: Identifier of the project.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET trashed_at = NULL WHERE id = ?", (project_id,)
            )

    def record_access(self, project_id: int, accessed_at: datetime) -> None:
        """Save the moment a project was opened.

        Args:
            project_id: Identifier of the project.
            accessed_at: When the project was opened.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET last_accessed_at = ? WHERE id = ?",
                (_to_text(accessed_at), project_id),
            )

    def set_status(self, project_id: int, status: ProjectStatus) -> None:
        """Save the situation of a project.

        Args:
            project_id: Identifier of the project.
            status: New situation.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET status = ? WHERE id = ?",
                (status.value, project_id),
            )

    def set_designer(self, project_id: int, designer: DesignerCredit) -> None:
        """Save the designer credit of a project.

        Args:
            project_id: Identifier of the project.
            designer: New credit.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET designer_name = ?, designer_source = ? "
                "WHERE id = ?",
                (designer.name, designer.source, project_id),
            )

    def set_fabric_setup(self, project_id: int, setup: FabricSetup | None) -> None:
        """Save the fabric and strands of a project.

        Args:
            project_id: Identifier of the project.
            setup: New setup, or None to follow the default again.
        """
        values = (None, None) if setup is None else (setup.count, setup.strands)
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE project SET fabric_count = ?, strands = ? WHERE id = ?",
                (*values, project_id),
            )

    def list_outside_trash(self, folder_id: int | None = None) -> list[Project]:
        """Return the projects that are not in the trash, last access first.

        A project never opened counts its creation as its last access. Ties
        go to the project created last.

        Args:
            folder_id: Only the projects of this folder, or None for all.

        Returns:
            The projects, most recently accessed first.
        """
        where = "trashed_at IS NULL"
        params: tuple[int, ...] = ()
        if folder_id is not None:
            where += " AND folder_id = ?"
            params = (folder_id,)
        with self._database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {COLUMNS} FROM project WHERE {where} "
                f"ORDER BY coalesce(last_accessed_at, created_at) DESC, id DESC",
                params,
            ).fetchall()
        return [_to_project(row) for row in rows]

    def list_trashed(self) -> list[Project]:
        """Return the projects in the trash, the last deleted first."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {COLUMNS} FROM project WHERE trashed_at IS NOT NULL "
                f"ORDER BY trashed_at DESC, id DESC"
            ).fetchall()
        return [_to_project(row) for row in rows]

    def remove(self, project_id: int) -> None:
        """Delete a project for good.

        Args:
            project_id: Identifier of the project.
        """
        with self._database.transaction() as conn:
            conn.execute("DELETE FROM project WHERE id = ?", (project_id,))
