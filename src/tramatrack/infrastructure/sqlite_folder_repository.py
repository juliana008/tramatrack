"""Folders saved in the SQLite database (ADR 002, ADR 003)."""

from collections.abc import Sequence
from typing import Any

from tramatrack.domain.folder import Folder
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

    def remove(self, folder_id: int) -> None:
        """Delete a folder. Its projects stay, in no folder.

        The foreign key of project.folder_id (ON DELETE SET NULL) takes the
        projects out of the folder in the same transaction.

        Args:
            folder_id: Identifier of the folder.
        """
        with self._database.transaction() as conn:
            conn.execute("DELETE FROM folder WHERE id = ?", (folder_id,))
