"""Folders saved in the SQLite database (ADR 002, ADR 003)."""

from collections.abc import Sequence
from typing import Any

from tramatrack.domain.folder import Folder, same_folder_name
from tramatrack.infrastructure.sqlite_database import Database

COLUMNS = "id, name, position"


def _to_folder(row: Sequence[Any]) -> Folder:
    folder_id, name, position = row
    return Folder(id=int(folder_id), name=str(name), position=int(position))


class SqliteFolderRepository:
    """FolderRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the folder table.
        """
        self._database = database

    def add(self, name: str) -> Folder:
        """Save a new folder at the end of the list.

        Args:
            name: Clean name of the folder.

        Returns:
            The saved folder, with its identifier and position.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"INSERT INTO folder (name, position) "
                f"SELECT ?, coalesce(max(position), 0) + 1 FROM folder "
                f"RETURNING {COLUMNS}",
                (name,),
            ).fetchone()
        return _to_folder(row)

    def get(self, folder_id: int) -> Folder | None:
        """Return a folder.

        Args:
            folder_id: Identifier of the folder.

        Returns:
            The folder, or None if there is none with this identifier.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                f"SELECT {COLUMNS} FROM folder WHERE id = ?", (folder_id,)
            ).fetchone()
        return None if row is None else _to_folder(row)

    def all(self) -> list[Folder]:
        """Return every folder, in the order of the list."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                f"SELECT {COLUMNS} FROM folder ORDER BY position, id"
            ).fetchall()
        return [_to_folder(row) for row in rows]

    def rename(self, folder_id: int, name: str) -> None:
        """Change the name of a folder.

        Args:
            folder_id: Identifier of the folder.
            name: Clean new name.
        """
        with self._database.transaction() as conn:
            conn.execute("UPDATE folder SET name = ? WHERE id = ?", (name, folder_id))

    def remove(self, folder_id: int) -> tuple[int, ...]:
        """Delete a folder. Its projects stay, in no folder.

        The foreign key of project.folder_id (ON DELETE SET NULL) takes the
        projects out of the folder in the same transaction.

        Args:
            folder_id: Identifier of the folder.

        Returns:
            The identifiers of the projects that were in the folder, the ones
            in the trash included.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT id FROM project WHERE folder_id = ? ORDER BY id", (folder_id,)
            ).fetchall()
            conn.execute("DELETE FROM folder WHERE id = ?", (folder_id,))
        return tuple(int(project_id) for (project_id,) in rows)

    def restore(self, folder: Folder, project_ids: tuple[int, ...]) -> None:
        """Save a removed folder again and put its projects back.

        A project that no longer exists, or that has been moved to another
        folder since, is left alone. When a folder with the same name was
        created in the meantime, the projects go to that one.

        Args:
            folder: The folder as it was before being removed.
            project_ids: The projects that were in it.
        """
        with self._database.transaction() as conn:
            existing = [
                int(folder_id)
                for folder_id, name in conn.execute("SELECT id, name FROM folder")
                if same_folder_name(str(name), folder.name)
            ]
            if existing:
                target = existing[0]
            else:
                target = int(
                    conn.execute(
                        "INSERT INTO folder (name, position) VALUES (?, ?) "
                        "RETURNING id",
                        (folder.name, folder.position),
                    ).fetchone()[0]
                )
            conn.executemany(
                "UPDATE project SET folder_id = ? WHERE id = ? AND folder_id IS NULL",
                [(target, project_id) for project_id in project_ids],
            )
