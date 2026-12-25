"""Skeins spent on each project in the app's database (RF56)."""

import sqlite3
from collections.abc import Collection, Mapping

from tramatrack.domain.stash import Stock
from tramatrack.domain.threads import ThreadKey
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_stash_repository import write_stock


def write_spent(
    conn: sqlite3.Connection,
    project_id: int,
    records: Collection[tuple[ThreadKey, bool]],
    informed: Collection[ThreadKey],
) -> None:
    """Add spent skeins and informed colors, in the open transaction.

    Args:
        conn: Connection with a transaction open.
        project_id: Identifier of the project.
        records: Thread of each skein spent, oldest first, and whether it was
            taken from the stash.
        informed: Threads the person confirmed.
    """
    conn.executemany(
        "INSERT INTO spent_skein (project_id, brand, code, from_stash) "
        "VALUES (?, ?, ?, ?)",
        [(project_id, *key, taken) for key, taken in records],
    )
    conn.executemany(
        "INSERT INTO spent_informed (project_id, brand, code) VALUES (?, ?, ?)",
        [(project_id, *key) for key in informed],
    )


class SqliteSpentRepository:
    """Implements SpentRepository with the spent_skein and spent_informed tables."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The app's database.
        """
        self._database = database

    def load(self, project_id: int) -> dict[ThreadKey, tuple[bool, ...]]:
        """Return the skeins spent on a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            For each thread, whether each skein was taken from the stash,
            oldest first.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT brand, code, from_stash FROM spent_skein "
                "WHERE project_id = ? ORDER BY id",
                (project_id,),
            ).fetchall()
        records: dict[ThreadKey, tuple[bool, ...]] = {}
        for brand, code, taken in rows:
            records[brand, code] = (*records.get((brand, code), ()), bool(taken))
        return records

    def informed(self, project_id: int) -> frozenset[ThreadKey]:
        """Return the threads the person confirmed for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The threads; empty when the project was never confirmed.
        """
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT brand, code FROM spent_informed WHERE project_id = ?",
                (project_id,),
            ).fetchall()
        return frozenset((brand, code) for brand, code in rows)

    def save(
        self,
        project_id: int,
        records: Mapping[ThreadKey, tuple[bool, ...]],
        stash: Mapping[ThreadKey, Stock],
        informed: Collection[ThreadKey] | None = None,
    ) -> None:
        """Replace the records of some colors and the stock, all or nothing.

        Args:
            project_id: Identifier of the project.
            records: The records of the colors that change.
            stash: The stock of the colors that change.
            informed: Threads now confirmed, or None to keep what there is.
        """
        with self._database.transaction() as conn:
            conn.executemany(
                "DELETE FROM spent_skein "
                "WHERE project_id = ? AND brand = ? AND code = ?",
                [(project_id, *key) for key in records],
            )
            if informed is not None:
                conn.execute(
                    "DELETE FROM spent_informed WHERE project_id = ?", (project_id,)
                )
            write_spent(
                conn,
                project_id,
                [(key, taken) for key, flags in records.items() for taken in flags],
                informed or (),
            )
            for key, stock in stash.items():
                write_stock(conn, key, stock)
