"""Stitches done, saved in the SQLite database."""

import sqlite3
from collections.abc import Collection

from tramatrack.infrastructure.sqlite_database import Database


def write_done(
    conn: sqlite3.Connection, project_id: int, marked: Collection[tuple[int, int]]
) -> None:
    """Save stitches as done, inside a transaction.

    Args:
        conn: Connection with an open transaction.
        project_id: Identifier of the project.
        marked: Stitches that are now done.
    """
    conn.executemany(
        "INSERT OR IGNORE INTO stitch_done VALUES (?, ?, ?)",
        [(project_id, row, col) for row, col in marked],
    )


class SqliteProgressRepository:
    """ProgressRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the stitch_done table.
        """
        self._database = database

    def load(self, project_id: int) -> frozenset[tuple[int, int]]:
        """Return the stitches done in a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The (row, col) pairs, counted from 0; empty when none is done.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT row, col FROM stitch_done WHERE project_id = ?",
                (project_id,),
            ).fetchall()
        return frozenset((int(row), int(col)) for row, col in rows)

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
        with self._database.transaction() as conn:
            write_done(conn, project_id, marked)
            conn.executemany(
                "DELETE FROM stitch_done WHERE project_id = ? AND row = ? AND col = ?",
                [(project_id, row, col) for row, col in unmarked],
            )
