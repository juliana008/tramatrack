"""Embroidery sessions of each project, saved in the SQLite database."""

from datetime import datetime, timedelta

from tramatrack.domain.session import EmbroiderySession
from tramatrack.infrastructure.sqlite_database import Database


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
        return int(row[0])

    def update(self, session_id: int, session: EmbroiderySession) -> None:
        """Save the time and the end a session has reached.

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

    def list(self, project_id: int) -> list[EmbroiderySession]:
        """Return the sessions of a project, oldest first.

        Args:
            project_id: Identifier of the project.

        Returns:
            The sessions as last saved, with the time not running.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT started_at, ended_at, seconds FROM session "
                "WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
        return [
            EmbroiderySession(
                datetime.fromisoformat(started_at),
                datetime.fromisoformat(ended_at),
                timedelta(seconds=seconds),
            )
            for started_at, ended_at, seconds in rows
        ]
