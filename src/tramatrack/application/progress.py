"""Use cases to keep the stitches done of a project (RF48)."""

from collections.abc import Callable
from datetime import datetime

from tramatrack.application.ports import ChartRepository, ProgressRepository
from tramatrack.application.projects import utc_now
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import StitchChart


class KeepProgress:
    """Open the progress of a project and save every change as it happens."""

    def __init__(
        self,
        repository: ProgressRepository,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        """Build the use case.

        Args:
            repository: Where the stitches done are saved.
            clock: Tells the current time.
        """
        self._repository = repository
        self._clock = clock

    def open(self, project_id: int, chart: StitchChart) -> StitchProgress:
        """Return the progress saved for a project.

        Args:
            project_id: Identifier of the project.
            chart: The chart of the project.

        Returns:
            The stitches done, with nothing pending.
        """
        return StitchProgress(chart, self._repository.load(project_id))

    def save(self, project_id: int, progress: StitchProgress) -> datetime:
        """Save what changed since the last save, in one transaction.

        If saving fails the changes stay pending, so the next save sends
        them again.

        Args:
            project_id: Identifier of the project.
            progress: The progress being changed.

        Returns:
            The moment of the save.
        """
        marked, unmarked = progress.pending_changes()
        if marked or unmarked:
            self._repository.apply(project_id, marked, unmarked)
            progress.mark_saved()
        return self._clock()


class MeasureProgress:
    """Tell how much of the chart of a project is already stitched (RF32)."""

    def __init__(self, charts: ChartRepository, progress: ProgressRepository) -> None:
        """Build the use case.

        Args:
            charts: Where the charts are saved.
            progress: Where the stitches done are saved.
        """
        self._charts = charts
        self._progress = progress

    def percent(self, project_id: int) -> int:
        """Return the whole percent of a project that is done.

        Args:
            project_id: Identifier of the project.

        Returns:
            From 0 to 100; 0 when the project has no chart.
        """
        chart = self._charts.load(project_id)
        if chart is None:
            return 0
        done = self._progress.load(project_id)
        return StitchProgress(chart, done).count_all().percent
