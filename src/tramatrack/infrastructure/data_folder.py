"""Location of the user's data folder, outside the repository (ADR 002)."""

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "TramaTrack"
DATABASE_FILE = "tramatrack.db"
CHARTS_FOLDER = "graficos"


@dataclass(frozen=True)
class DataFolder:
    """The folder that holds the database and the local copies of charts.

    Attributes:
        root: Base folder of the user's data.
    """

    root: Path

    @classmethod
    def default(cls) -> "DataFolder":
        r"""Return the platform's user data folder.

        That is %LOCALAPPDATA%\TramaTrack on Windows and
        ~/.local/share/TramaTrack on Linux.

        Returns:
            The default data folder. It is not created here.
        """
        return cls(Path(user_data_dir(APP_NAME, appauthor=False)))

    @property
    def database_path(self) -> Path:
        """Path of the SQLite database file."""
        return self.root / DATABASE_FILE

    def chart_dir(self, chart_id: int) -> Path:
        """Return the folder for a chart's local copy, creating it if needed.

        Args:
            chart_id: Identifier of the chart in the database.

        Returns:
            The folder graficos/<chart_id> inside the data folder.

        Raises:
            ValueError: If chart_id is not a positive integer.
        """
        if isinstance(chart_id, bool) or chart_id < 1:
            msg = f"chart_id must be a positive integer, got {chart_id!r}"
            raise ValueError(msg)
        folder = self.root / CHARTS_FOLDER / str(chart_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder
