"""Embroidery sessions of each project, saved in the SQLite database."""

import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta

from tramatrack.domain.session import EmbroiderySession
from tramatrack.infrastructure.sqlite_database import Database


def insert_session(
    conn: sqlite3.Connection, project_id: int, session: EmbroiderySession
) -> int:
    """Save a new session, inside a transaction.

    Args:
        conn: Connection with an open transaction.
        project_id: Identifier of the project.
        session: The session to keep.

    Returns:
        The identifier of the session.
    """
    row = conn.execute(
        "INSERT INTO session (project_id, started_at, ended_at, seconds) "
        "VALUES (?, ?, ?, ?) RETURNING id",
        (
            project_id,
            session.started_at.isoformat(),
            session.ended_at.isoformat(),
            session.counted.total_seconds(),
        ),
    ).fetchone()
    _save_stitches(conn, int(row[0]), session)
    return int(row[0])


def _save_stitches(
    conn: sqlite3.Connection, session_id: int, session: EmbroiderySession
) -> None:
    """Replace the stitches saved for a session, inside a transaction."""
    conn.execute("DELETE FROM session_stitches WHERE session_id = ?", (session_id,))
    conn.executemany(
        "INSERT INTO session_stitches (session_id, color, stitches) VALUES (?, ?, ?)",
        [(session_id, color, count) for color, count in session.stitches.items()],
    )


class SqliteSessionRepository:
    """SessionRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the session table.
        """
        self._database = database

    def add(self, project_id: int, session: EmbroiderySession) -> int:
        """Save a new session.

        Args:
            project_id: Identifier of the project.
            session: The session that started.

        Returns:
            The identifier of the session.
        """
        with self._database.transaction() as conn:
            return insert_session(conn, project_id, session)

    def update(self, session_id: int, session: EmbroiderySession) -> None:
        """Save the time, the end and the stitches a session has reached.

        Args:
            session_id: Identifier of the session.
            session: The session as it is now.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "UPDATE session SET ended_at = ?, seconds = ? WHERE id = ?",
                (
                    session.ended_at.isoformat(),
                    session.counted.total_seconds(),
                    session_id,
                ),
            )
            _save_stitches(conn, session_id, session)

    def list(self, project_id: int) -> list[EmbroiderySession]:
        """Return the sessions of a project, oldest first.

        Args:
            project_id: Identifier of the project.

        Returns:
            The sessions as last saved, with the time not running.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT id, started_at, ended_at, seconds FROM session "
                "WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
            stitches: defaultdict[int, dict[int, int]] = defaultdict(dict)
            for session_id, color, count in conn.execute(
                "SELECT session_id, color, stitches FROM session_stitches "
                "JOIN session ON session.id = session_id WHERE project_id = ?",
                (project_id,),
            ):
                stitches[session_id][color] = count
        return [
            EmbroiderySession(
                datetime.fromisoformat(started_at),
                datetime.fromisoformat(ended_at),
                timedelta(seconds=seconds),
                stitches=stitches[session_id],
            )
            for session_id, started_at, ended_at, seconds in rows
        ]
