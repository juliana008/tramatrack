"""Preferences of the person in the app's database."""

from tramatrack.infrastructure.sqlite_database import Database


class SqliteSettingsRepository:
    """Implements SettingsRepository with the setting table."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: The app's database.
        """
        self._database = database

    def get(self, name: str) -> str | None:
        """Return a preference.

        Args:
            name: Name of the preference.

        Returns:
            Its value, or None when it was never saved.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                "SELECT value FROM setting WHERE name = ?", (name,)
            ).fetchone()
        return None if row is None else str(row[0])

    def set(self, name: str, value: str) -> None:
        """Save a preference.

        Args:
            name: Name of the preference.
            value: New value.
        """
        with self._database.transaction() as conn:
            conn.execute(
                "INSERT INTO setting (name, value) VALUES (?, ?) "
                "ON CONFLICT (name) DO UPDATE SET value = excluded.value",
                (name, value),
            )
