"""Charts saved in the SQLite database (ADR 003)."""

import sqlite3

import numpy as np

from tramatrack.domain.colors import HalfStitch
from tramatrack.domain.grid import Grid
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.sqlite_database import Database

CELL_TYPE = np.dtype("<u2")
"""One little-endian unsigned 16-bit color index per cell."""


def write_chart(conn: sqlite3.Connection, project_id: int, chart: StitchChart) -> None:
    """Save the chart of a project, replacing any, inside a transaction.

    Args:
        conn: Connection with an open transaction.
        project_id: Identifier of the project.
        chart: The chart to keep.
    """
    grid = chart.grid
    cells = np.array(chart.cells, dtype=CELL_TYPE).tobytes()
    conn.execute("DELETE FROM chart WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM chart_color WHERE project_id = ?", (project_id,))
    conn.execute("DELETE FROM chart_half WHERE project_id = ?", (project_id,))
    conn.execute(
        "INSERT INTO chart VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            project_id,
            grid.cols,
            grid.rows,
            *grid.top_left,
            *grid.top_right,
            *grid.bottom_right,
            *grid.bottom_left,
            cells,
        ),
    )
    conn.executemany(
        "INSERT INTO chart_color VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                project_id,
                position,
                color.name,
                *color.rgb,
                color.symbol,
                color.brand,
                color.code,
                int(color.fabric),
                int(color.suggested),
            )
            for position, color in enumerate(chart.colors)
        ],
    )
    conn.executemany(
        "INSERT OR IGNORE INTO chart_half VALUES (?, ?, ?, ?)",
        [(project_id, h.row, h.col, h.color) for h in chart.halves],
    )


class SqliteChartRepository:
    """ChartRepository on the application's SQLite database."""

    def __init__(self, database: Database) -> None:
        """Use an open database.

        Args:
            database: Database with the chart tables.
        """
        self._database = database

    def save(self, project_id: int, chart: StitchChart) -> None:
        """Save the chart of a project, replacing any earlier one.

        Args:
            project_id: Identifier of the project.
            chart: The chart to keep.
        """
        with self._database.transaction() as conn:
            write_chart(conn, project_id, chart)

    def load(self, project_id: int) -> StitchChart | None:
        """Return the chart saved for a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The chart, or None when the project has none.
        """
        with self._database.transaction() as conn:
            head = conn.execute(
                "SELECT cols, rows, top_left_x, top_left_y, top_right_x, "
                "top_right_y, bottom_right_x, bottom_right_y, bottom_left_x, "
                "bottom_left_y, cells FROM chart WHERE project_id = ?",
                (project_id,),
            ).fetchone()
            if head is None:
                return None
            colors = conn.execute(
                "SELECT name, red, green, blue, symbol, brand, code, fabric, suggested "
                "FROM chart_color WHERE project_id = ? ORDER BY position",
                (project_id,),
            ).fetchall()
            halves = conn.execute(
                "SELECT row, col, color FROM chart_half WHERE project_id = ? "
                "ORDER BY row, col, color",
                (project_id,),
            ).fetchall()
        cols, rows = int(head[0]), int(head[1])
        x = [float(v) for v in head[2:10]]
        grid = Grid(
            cols,
            rows,
            top_left=(x[0], x[1]),
            top_right=(x[2], x[3]),
            bottom_right=(x[4], x[5]),
            bottom_left=(x[6], x[7]),
        )
        table = np.frombuffer(head[10], dtype=CELL_TYPE).reshape(rows, cols)
        return StitchChart(
            grid=grid,
            colors=tuple(
                ChartColor(
                    name=str(name),
                    rgb=(int(red), int(green), int(blue)),
                    symbol=str(symbol),
                    brand=str(brand),
                    code=str(code),
                    fabric=bool(fabric),
                    suggested=bool(suggested),
                )
                for name, red, green, blue, symbol, brand, code, fabric, suggested in (
                    colors
                )
            ),
            cells=tuple(tuple(int(i) for i in row) for row in table),
            halves=tuple(HalfStitch(int(r), int(c), int(k)) for r, c, k in halves),
        )
