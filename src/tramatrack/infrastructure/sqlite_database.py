"""SQLite database in WAL mode with one transaction per action (ADR 002)."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from types import TracebackType
from typing import Self

MIGRATIONS: tuple[str, ...] = (
    # 1: projects (RF01). Dates are ISO 8601 text; trashed_at NULL = not in trash.
    """
    CREATE TABLE project (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        created_at TEXT NOT NULL,
        trashed_at TEXT
    );
    """,
    # 2: folders (RF02). position orders the list; folder_id NULL = no folder.
    """
    CREATE TABLE folder (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        position INTEGER NOT NULL
    );
    ALTER TABLE project
        ADD COLUMN folder_id INTEGER REFERENCES folder (id) ON DELETE SET NULL;
    CREATE INDEX project_folder_id ON project (folder_id);
    """,
    # 3: last access (RF03). NULL = never opened; created_at counts then.
    """
    ALTER TABLE project ADD COLUMN last_accessed_at TEXT;
    """,
    # 4: status (RF04). Existing projects stay "in_progress".
    """
    ALTER TABLE project ADD COLUMN status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'paused', 'completed'));
    """,
    # 5: designer credit (RNF04). Empty text = not informed; existing projects
    # keep their data and start without a credit.
    """
    ALTER TABLE project ADD COLUMN designer_name TEXT NOT NULL DEFAULT '';
    ALTER TABLE project ADD COLUMN designer_source TEXT NOT NULL DEFAULT '';
    """,
    # 6: the chart of a project (ADR 003). cells holds one little-endian
    # unsigned 16-bit color index per cell, row by row from the top left.
    """
    CREATE TABLE chart (
        project_id INTEGER PRIMARY KEY REFERENCES project (id) ON DELETE CASCADE,
        cols INTEGER NOT NULL CHECK (cols > 0),
        rows INTEGER NOT NULL CHECK (rows > 0),
        top_left_x REAL NOT NULL, top_left_y REAL NOT NULL,
        top_right_x REAL NOT NULL, top_right_y REAL NOT NULL,
        bottom_right_x REAL NOT NULL, bottom_right_y REAL NOT NULL,
        bottom_left_x REAL NOT NULL, bottom_left_y REAL NOT NULL,
        cells BLOB NOT NULL
    );
    CREATE TABLE chart_color (
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        name TEXT NOT NULL,
        red INTEGER NOT NULL, green INTEGER NOT NULL, blue INTEGER NOT NULL,
        symbol TEXT NOT NULL,
        brand TEXT NOT NULL,
        code TEXT NOT NULL,
        fabric INTEGER NOT NULL CHECK (fabric IN (0, 1)),
        PRIMARY KEY (project_id, position)
    );
    CREATE TABLE chart_half (
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        row INTEGER NOT NULL,
        col INTEGER NOT NULL,
        color INTEGER NOT NULL,
        PRIMARY KEY (project_id, row, col, color)
    );
    """,
    # 7: stitches done (RF48). One row per stitch done, changed as it is marked.
    """
    CREATE TABLE stitch_done (
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        row INTEGER NOT NULL,
        col INTEGER NOT NULL,
        PRIMARY KEY (project_id, row, col)
    ) WITHOUT ROWID;
    """,
    # 8: where the person left the chart (RF26), one row per project.
    """
    CREATE TABLE view_state (
        project_id INTEGER PRIMARY KEY REFERENCES project (id) ON DELETE CASCADE,
        mode TEXT NOT NULL,
        fitted INTEGER NOT NULL CHECK (fitted IN (0, 1)),
        cell_size REAL NOT NULL,
        center_col REAL NOT NULL,
        center_row REAL NOT NULL,
        active_color INTEGER
    );
    """,
    # 9: embroidery sessions (RF34). seconds is the time without the pauses;
    # ended_at is the last moment known while the session is open.
    """
    CREATE TABLE session (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        started_at TEXT NOT NULL,
        ended_at TEXT NOT NULL,
        seconds REAL NOT NULL CHECK (seconds >= 0)
    );
    CREATE INDEX session_project_id ON session (project_id);
    """,
    # 10: stitches done in each session, by color (RF35). Negative when more
    # were unmarked than marked.
    """
    CREATE TABLE session_stitches (
        session_id INTEGER NOT NULL REFERENCES session (id) ON DELETE CASCADE,
        color INTEGER NOT NULL,
        stitches INTEGER NOT NULL,
        PRIMARY KEY (session_id, color)
    ) WITHOUT ROWID;
    """,
    # 11: preferences of the person, such as the text size.
    """
    CREATE TABLE setting (
        name TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) WITHOUT ROWID;
    """,
    # 12: threads of the imported catalog (RF39). Importing another catalog
    # replaces every row, so what the person says about a thread goes elsewhere.
    """
    CREATE TABLE thread (
        brand TEXT NOT NULL,
        code TEXT NOT NULL,
        red INTEGER NOT NULL, green INTEGER NOT NULL, blue INTEGER NOT NULL,
        PRIMARY KEY (brand, code)
    ) WITHOUT ROWID;
    """,
    # 13: whether the thread of a chart color is only a suggestion (RF20).
    # Charts saved before had codes from the legend only.
    """
    ALTER TABLE chart_color ADD COLUMN suggested INTEGER NOT NULL DEFAULT 0
        CHECK (suggested IN (0, 1));
    """,
    # 14: fabric count and strands (RF55). NULL = never chosen, so the project
    # follows the default of Configurações.
    """
    ALTER TABLE project ADD COLUMN fabric_count INTEGER
        CHECK (fabric_count IN (11, 14, 16, 18));
    ALTER TABLE project ADD COLUMN strands INTEGER
        CHECK (strands BETWEEN 1 AND 12);
    """,
    # 15: skeins the person has (RF41). Apart from the thread table, so that
    # importing another catalog keeps it; brand and code as in thread_key.
    """
    CREATE TABLE stash (
        brand TEXT NOT NULL,
        code TEXT NOT NULL,
        skeins INTEGER NOT NULL CHECK (skeins BETWEEN 0 AND 999),
        PRIMARY KEY (brand, code)
    ) WITHOUT ROWID;
    """,
    # 16: the started skein of each color (RF42), in quarters left of it.
    """
    ALTER TABLE stash ADD COLUMN started INTEGER NOT NULL DEFAULT 0
        CHECK (started BETWEEN 0 AND 3);
    """,
    # 17: skeins spent on each project (RF56), one row per skein so that undo
    # gives back exactly what left the stash, and the colors the person
    # confirmed, the only ones that adjust the estimate.
    """
    CREATE TABLE spent_skein (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        brand TEXT NOT NULL,
        code TEXT NOT NULL,
        from_stash INTEGER NOT NULL CHECK (from_stash IN (0, 1))
    );
    CREATE INDEX spent_skein_project_id ON spent_skein (project_id);
    CREATE TABLE spent_informed (
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        brand TEXT NOT NULL,
        code TEXT NOT NULL,
        PRIMARY KEY (project_id, brand, code)
    ) WITHOUT ROWID;
    """,
    # 18: what a catalog table says about a thread (RF40): whether it is one
    # plain color, its name, and the equivalent DMC codes separated by commas.
    """
    ALTER TABLE thread ADD COLUMN solid INTEGER NOT NULL DEFAULT 1
        CHECK (solid IN (0, 1));
    ALTER TABLE thread ADD COLUMN color_name TEXT NOT NULL DEFAULT '';
    ALTER TABLE thread ADD COLUMN dmc TEXT NOT NULL DEFAULT '';
    """,
    # 19: the color the fabric of each project is drawn with.
    """
    ALTER TABLE view_state ADD COLUMN fabric TEXT NOT NULL DEFAULT 'raw';
    """,
    # 20: photos of each project; name is the copy in fotos/<project_id>.
    """
    CREATE TABLE photo (
        id INTEGER PRIMARY KEY,
        project_id INTEGER NOT NULL REFERENCES project (id) ON DELETE CASCADE,
        name TEXT NOT NULL,
        added_at TEXT NOT NULL
    );
    CREATE INDEX photo_project_id ON photo (project_id);
    """,
)
"""Schema migrations, in order. Migration n brings the schema to version n.

Append new scripts at the end and never edit one that was already released.
"""

BUSY_TIMEOUT_MS = 5000


class SchemaTooNewError(RuntimeError):
    """The database was written by a newer version of the application."""


class Database:
    """Connection to the application's SQLite database.

    The connection runs in autocommit mode: every change must happen inside
    transaction(), which commits on success and rolls back on error.
    """

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Wrap an open connection. Use Database.open instead.

        Args:
            connection: A connection opened with autocommit=True.
        """
        self._connection = connection

    @classmethod
    def open(cls, path: Path, migrations: Sequence[str] = MIGRATIONS) -> Self:
        """Open or create the database and bring its schema up to date.

        Args:
            path: Database file. Missing parent folders are created.
            migrations: Schema migrations, in order.

        Returns:
            The open database.

        Raises:
            SchemaTooNewError: If the file has a newer schema than migrations.
            sqlite3.Error: If the file cannot be opened or migrated.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path, autocommit=True)
        database = cls(connection)
        try:
            database._configure()
            database._migrate(migrations)
        except BaseException:
            connection.close()
            raise
        return database

    @property
    def schema_version(self) -> int:
        """Schema version stored in the file (PRAGMA user_version)."""
        row = self._connection.execute("PRAGMA user_version").fetchone()
        return int(row[0])

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run one user action as a single transaction.

        Yields:
            The connection, to run statements on.

        Raises:
            RuntimeError: If a transaction is already open.
        """
        if self._connection.in_transaction:
            msg = "a transaction is already open"
            raise RuntimeError(msg)
        self._connection.execute("BEGIN IMMEDIATE")
        try:
            yield self._connection
        except BaseException:
            self._connection.execute("ROLLBACK")
            raise
        self._connection.execute("COMMIT")

    def close(self) -> None:
        """Close the connection."""
        self._connection.close()

    def __enter__(self) -> Self:
        """Return the database for use in a with block."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the connection at the end of a with block."""
        self.close()

    def _configure(self) -> None:
        mode = self._connection.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if str(mode).lower() != "wal":
            msg = f"could not enable WAL mode, got {mode!r}"
            raise sqlite3.OperationalError(msg)
        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")

    def _migrate(self, migrations: Sequence[str]) -> None:
        current = self.schema_version
        if current > len(migrations):
            msg = (
                f"database schema version {current} is newer than "
                f"this application supports ({len(migrations)})"
            )
            raise SchemaTooNewError(msg)
        for version, script in enumerate(migrations[current:], start=current + 1):
            try:
                self._connection.executescript(
                    f"BEGIN IMMEDIATE;\n{script}\n;"
                    f"PRAGMA user_version = {version};\nCOMMIT;"
                )
            except BaseException:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise
