"""Use cases to create a project from an imported chart and to open it again."""

from pathlib import Path

from tramatrack.application.folders import ManageFolders
from tramatrack.application.ports import ChartRepository, ProjectFiles
from tramatrack.application.projects import ManageProjects
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.project import Project
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.threads import Thread


class CreateProjectFromChart:
    """Create a project that keeps the chart the person confirmed (ADR 002, 003)."""

    def __init__(
        self,
        projects: ManageProjects,
        folders: ManageFolders,
        files: ProjectFiles,
        charts: ChartRepository,
    ) -> None:
        """Build the use case.

        Args:
            projects: Use cases for projects.
            folders: Use cases for folders.
            files: Local copies of the chart files.
            charts: Where the chart data is saved.
        """
        self._projects = projects
        self._folders = folders
        self._files = files
        self._charts = charts

    def run(
        self,
        name: str,
        folder_id: int | None,
        source: Path | None,
        chart: StitchChart,
        fabric_setup: FabricSetup | None = None,
    ) -> Project:
        """Create the project, keep the file and save the chart.

        If anything fails after the project exists, the project is removed,
        so no half-made project is left in the list.

        Args:
            name: Name typed by the person.
            folder_id: Folder of the project, or None for no folder.
            source: The file the chart was imported from, or None.
            chart: The chart the person confirmed.
            fabric_setup: Fabric and strands chosen for the project.

        Returns:
            The new project.

        Raises:
            InvalidProjectNameError: If the name is empty.
            FolderNotFoundError: If the folder does not exist.
        """
        project = self._projects.create(name)
        try:
            if folder_id is not None:
                project = self._folders.move_project(project.id, folder_id)
            if fabric_setup is not None:
                project = self._projects.set_fabric_setup(project.id, fabric_setup)
            if source is not None:
                self._files.store(project.id, source)
            self._charts.save(project.id, chart)
        except BaseException:
            self._projects.discard_duplicate(project.id)
            raise
        return project


class OpenChart:
    """Load the chart saved in a project."""

    def __init__(self, charts: ChartRepository) -> None:
        """Build the use case.

        Args:
            charts: Where the chart data is saved.
        """
        self._charts = charts

    def run(self, project_id: int) -> StitchChart | None:
        """Return the chart of a project.

        Args:
            project_id: Identifier of the project.

        Returns:
            The chart, or None when the project has none saved.
        """
        return self._charts.load(project_id)


class ChangeChartThread:
    """Link a color of a saved chart to another thread (RF20)."""

    def __init__(self, charts: ChartRepository) -> None:
        """Build the use case.

        Args:
            charts: Where the chart data is saved.
        """
        self._charts = charts

    def run(
        self, project_id: int, index: int, thread: Thread | None
    ) -> StitchChart | None:
        """Change the thread of one color and save the chart.

        Args:
            project_id: Identifier of the project.
            index: Position of the color in the list.
            thread: The thread, or None for no thread.

        Returns:
            The chart as saved, or None when the project has none.
        """
        chart = self._charts.load(project_id)
        if chart is None:
            return None
        changed = chart.with_thread(index, thread)
        self._charts.save(project_id, changed)
        return changed
