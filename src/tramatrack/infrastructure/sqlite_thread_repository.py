"""Threads of the imported catalog in the app's database (RF39)."""

from collections.abc import Sequence

from tramatrack.domain.threads import Thread, code_order
from tramatrack.infrastructure.sqlite_database import Database


class SqliteThreadRepository:
    """Implements ThreadRepository with the thread table."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The app's database.
        """
        self._database = database

    def replace_brands(self, threads: Sequence[Thread]) -> None:
        """Save a catalog in the place of the current one of the same brands.

        Args:
            threads: The threads, each brand and code only once.
        """
        with self._database.transaction() as conn:
            conn.executemany(
                "DELETE FROM thread WHERE brand = ?",
                [(brand,) for brand in {thread.brand for thread in threads}],
            )
            conn.executemany(
                "INSERT INTO thread "
                "(brand, code, red, green, blue, solid, color_name, dmc) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        thread.brand,
                        thread.code,
                        *thread.rgb,
                        thread.solid,
                        thread.color_name,
                        ",".join(thread.dmc),
                    )
                    for thread in threads
                ],
            )

    def list(self) -> list[Thread]:
        """Return the saved threads, ordered by brand and code."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT brand, code, red, green, blue, solid, color_name, dmc "
                "FROM thread"
            ).fetchall()
        threads = [
            Thread(
                brand,
                code,
                (red, green, blue),
                solid=bool(solid),
                color_name=color_name,
                dmc=tuple(dmc.split(",")) if dmc else (),
            )
            for brand, code, red, green, blue, solid, color_name, dmc in rows
        ]
        return sorted(threads, key=lambda item: (item.brand, code_order(item.code)))
