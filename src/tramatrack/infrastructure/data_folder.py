"""Location of the user's data folder, outside the repository (ADR 002)."""

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir

APP_NAME = "TramaTrack"
DATABASE_FILE = "tramatrack.db"
CHARTS_FOLDER = "graficos"
PHOTOS_FOLDER = "fotos"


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

    def project_chart_dir(self, project_id: int) -> Path:
        """Return a project's chart folder, creating it if needed.

        The folder holds the local copies of all of the project's chart
        files, so the project keeps working if an original file is moved or
        deleted (ADR 002).

        Args:
            project_id: Identifier of the project in the database.

        Returns:
            The folder graficos/<project_id> inside the data folder.

        Raises:
            ValueError: If project_id is not a positive integer.
        """
        folder = self.project_chart_path(project_id)
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def project_chart_path(self, project_id: int) -> Path:
        """Return where a project's chart folder is, without creating it.

        Args:
            project_id: Identifier of the project in the database.

        Returns:
            The path graficos/<project_id> inside the data folder.

        Raises:
            ValueError: If project_id is not a positive integer.
        """
        return self._project_folder(CHARTS_FOLDER, project_id)

    def project_photo_path(self, project_id: int) -> Path:
        """Return where a project's photo folder is, without creating it.

        Args:
            project_id: Identifier of the project in the database.

        Returns:
            The path fotos/<project_id> inside the data folder.

        Raises:
            ValueError: If project_id is not a positive integer.
        """
        return self._project_folder(PHOTOS_FOLDER, project_id)

    def _project_folder(self, kind: str, project_id: int) -> Path:
        if isinstance(project_id, bool) or project_id < 1:
            msg = f"project_id must be a positive integer, got {project_id!r}"
            raise ValueError(msg)
        return self.root / kind / str(project_id)
