"""Threads of the imported catalog in the app's database (RF39)."""

from collections.abc import Sequence

from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.sqlite_database import Database


class SqliteThreadRepository:
    """Implements ThreadRepository with the thread table."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The app's database.
        """
        self._database = database

    def replace_all(self, threads: Sequence[Thread]) -> None:
        """Save a catalog in the place of the current one.

        Args:
            threads: The threads, each brand and code only once.
        """
        with self._database.transaction() as conn:
            conn.execute("DELETE FROM thread")
            conn.executemany(
                "INSERT INTO thread (brand, code, red, green, blue) "
                "VALUES (?, ?, ?, ?, ?)",
                [(thread.brand, thread.code, *thread.rgb) for thread in threads],
            )

    def list(self) -> list[Thread]:
        """Return the saved threads, ordered by brand and code."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT brand, code, red, green, blue FROM thread ORDER BY brand, code"
            ).fetchall()
        return [
            Thread(brand, code, (red, green, blue))
            for brand, code, red, green, blue in rows
        ]
