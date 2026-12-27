"""Record of the photos of each project in SQLite."""

import sqlite3
from datetime import datetime

from tramatrack.domain.photo import Photo
from tramatrack.infrastructure.sqlite_database import Database

_SELECT = "SELECT id, project_id, name, added_at FROM photo"
_NEWEST_FIRST = "ORDER BY added_at DESC, id DESC"


class SqlitePhotoRepository:
    """PhotoRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The application's database.
        """
        self._database = database

    def add(self, project_id: int, name: str, added_at: datetime) -> Photo:
        """Record a photo of a project and return it."""
        with self._database.transaction() as conn:
            photo_id = insert_photo(conn, project_id, name, added_at)
        return Photo(photo_id, project_id, name, added_at)

    def get(self, photo_id: int) -> Photo | None:
        """Return a photo, or None when there is none with this identifier."""
        photos = self._select(f"{_SELECT} WHERE id = ?", (photo_id,))
        return photos[0] if photos else None

    def all(self) -> list[Photo]:
        """Return every photo, the newest first."""
        return self._select(f"{_SELECT} {_NEWEST_FIRST}", ())

    def of_project(self, project_id: int) -> list[Photo]:
        """Return the photos of a project, the newest first."""
        return self._select(
            f"{_SELECT} WHERE project_id = ? {_NEWEST_FIRST}", (project_id,)
        )

    def remove(self, photo_id: int) -> None:
        """Delete the record of a photo."""
        with self._database.transaction() as conn:
            conn.execute("DELETE FROM photo WHERE id = ?", (photo_id,))

    def _select(self, sql: str, values: tuple[int, ...]) -> list[Photo]:
        with self._database.transaction() as conn:
            rows = conn.execute(sql, values).fetchall()
        return [
            Photo(row[0], row[1], row[2], datetime.fromisoformat(row[3]))
            for row in rows
        ]


def insert_photo(
    conn: sqlite3.Connection, project_id: int, name: str, added_at: datetime
) -> int:
    """Insert a photo inside an open transaction and return its identifier."""
    row = conn.execute(
        "INSERT INTO photo (project_id, name, added_at) VALUES (?, ?, ?) RETURNING id",
        (project_id, name, added_at.isoformat()),
    ).fetchone()
    return int(row[0])
