"""Chart files of each project in the user's data folder (ADR 002)."""

import shutil
from pathlib import Path

from tramatrack.infrastructure.data_folder import DataFolder


class ProjectChartFiles:
    """ProjectFiles on the graficos/<project id> folders of the data folder."""

    def __init__(self, data_folder: DataFolder) -> None:
        """Use a data folder.

        Args:
            data_folder: Folder that holds the projects' chart folders.
        """
        self._data_folder = data_folder

    def copy(self, source_id: int, target_id: int) -> None:
        """Copy the chart files of one project to another.

        Nothing is created when the source project has no chart folder.

        Args:
            source_id: Project whose files are copied.
            target_id: Project that receives the copies.
        """
        source = self._data_folder.project_chart_path(source_id)
        target = self._data_folder.project_chart_path(target_id)
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)

    def store(self, project_id: int, source: Path) -> Path:
        """Keep a copy of a chart file in the folder of a project.

        The original stays where it is. A name already taken gets a number,
        as in "grafico (2).png".

        Args:
            project_id: Project that owns the copy.
            source: The file chosen by the person.

        Returns:
            Where the copy is.
        """
        folder = self._data_folder.project_chart_dir(project_id)
        target = folder / source.name
        number = 2
        while target.exists():
            target = folder / f"{source.stem} ({number}){source.suffix}"
            number += 1
        shutil.copy2(source, target)
        return target

    def remove(self, project_id: int) -> None:
        """Delete the chart files of a project, if there are any.

        Args:
            project_id: Project whose files are deleted.
        """
        folder = self._data_folder.project_chart_path(project_id)
        if folder.is_dir():
            shutil.rmtree(folder)
