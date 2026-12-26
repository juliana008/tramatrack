"""View state of each project, saved in the SQLite database."""

import sqlite3

from tramatrack.domain.view_state import ViewState
from tramatrack.infrastructure.sqlite_database import Database


def write_view_state(
    conn: sqlite3.Connection, project_id: int, state: ViewState
) -> None:
    """Save the view state of a project, replacing any, inside a transaction.

    Args:
        conn: Connection with an open transaction.
        project_id: Identifier of the project.
        state: The state to keep.
    """
    conn.execute(
        "INSERT OR REPLACE INTO view_state VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            state.mode,
            int(state.fitted),
            state.cell_size,
            state.center_col,
            state.center_row,
            state.active_color,
            state.fabric,
        ),
    )


class SqliteViewStateRepository:
    """ViewStateRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the view_state table.
        """
        self._database = database

    def load(self, project_id: int) -> ViewState | None:
        """Return the view state saved for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The state, or None when none was saved.
        """
        with self._database.transaction() as conn:
            row = conn.execute(
                "SELECT mode, fitted, cell_size, center_col, center_row, active_color,"
                " fabric FROM view_state WHERE project_id = ?",
                (project_id,),
            ).fetchone()
        if row is None:
            return None
        mode, fitted, cell_size, center_col, center_row, active, fabric = row
        return ViewState(
            str(mode),
            bool(fitted),
            float(cell_size),
            float(center_col),
            float(center_row),
            None if active is None else int(active),
            str(fabric),
        )

    def save(self, project_id: int, state: ViewState) -> None:
        """Save the view state of a project, replacing the earlier one.

        Args:
            project_id: Identifier of the project.
            state: The state to keep.
        """
        with self._database.transaction() as conn:
            write_view_state(conn, project_id, state)
