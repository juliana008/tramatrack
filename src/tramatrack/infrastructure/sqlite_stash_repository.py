"""Skeins of the person in the app's database (RF41, RF42)."""

import sqlite3

from tramatrack.domain.stash import Stock
from tramatrack.domain.threads import ThreadKey
from tramatrack.infrastructure.sqlite_database import Database


def write_stock(conn: sqlite3.Connection, key: ThreadKey, stock: Stock) -> None:
    """Save the stock of one color, in the open transaction.

    Args:
        conn: Connection with a transaction open.
        key: The color.
        stock: What the person has of it; an empty one removes the color.
    """
    if stock.is_empty:
        conn.execute("DELETE FROM stash WHERE brand = ? AND code = ?", key)
    else:
        conn.execute(
            "INSERT INTO stash (brand, code, skeins, started) "
            "VALUES (?, ?, ?, ?) ON CONFLICT (brand, code) DO UPDATE "
            "SET skeins = excluded.skeins, started = excluded.started",
            (*key, stock.skeins, stock.started),
        )


class SqliteStashRepository:
    """Implements StashRepository with the stash table."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The app's database.
        """
        self._database = database

    def load(self) -> dict[ThreadKey, Stock]:
        """Return the stock of every color that is not empty."""
        with self._database.transaction() as conn:
            rows = conn.execute(
                "SELECT brand, code, skeins, started FROM stash"
            ).fetchall()
        return {(brand, code): Stock(*counts) for brand, code, *counts in rows}

    def save(self, key: ThreadKey, stock: Stock) -> None:
        """Save the stock of one color.

        Args:
            key: The color.
            stock: What the person has of it; an empty one removes the color.
        """
        with self._database.transaction() as conn:
            write_stock(conn, key, stock)
