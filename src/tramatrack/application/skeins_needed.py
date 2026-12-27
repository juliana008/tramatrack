"""Use case to tell the skeins the open projects ask for (RF43)."""

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction

from tramatrack.application.ports import (
    ChartRepository,
    ProgressRepository,
    ProjectRepository,
)
from tramatrack.application.projects import ProjectSummary
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.project import Project, ProjectStatus
from tramatrack.domain.skeins_needed import (
    ColorLeft,
    SkeinNeed,
    colors_left,
    skein_need,
    stitches_left,
)
from tramatrack.domain.threads import ThreadKey


@dataclass(frozen=True)
class ProjectNeed:
    """What an open project still asks for.

    Attributes:
        project: The project.
        need: The skeins for the stitches not done yet.
        colors: The colors those stitches are of.
        threads: Keys of the threads of the chart, finished colors included.
    """

    project: Project
    need: SkeinNeed
    colors: tuple[ColorLeft, ...]
    threads: frozenset[ThreadKey]


class CountSkeinsNeeded:
    """Count the skeins that the stitches still to do will use."""

    def __init__(
        self,
        projects: ProjectRepository,
        charts: ChartRepository,
        progress: ProgressRepository,
        default_setup: Callable[[], FabricSetup],
        adjustment: Callable[[], Fraction] = lambda: Fraction(1),
    ) -> None:
        """Build the use case.

        Args:
            projects: Where the projects are saved.
            charts: Where the charts are saved.
            progress: Where the stitches done are saved.
            default_setup: Gives the fabric and strands of the projects that
                have none of their own.
            adjustment: Gives the factor learned from the skeins spent.
        """
        self._projects = projects
        self._charts = charts
        self._progress = progress
        self._default_setup = default_setup
        self._adjustment = adjustment

    def run(self) -> list[ProjectNeed]:
        """Return what each open project asks for, last access first.

        Completed projects and the ones in the trash are left out, and so is
        a project without a chart.
        """
        default = self._default_setup()
        factor = self._adjustment()
        needs = []
        for project in self._projects.list_outside_trash():
            chart = self._charts.load(project.id)
            if chart is None:
                continue
            done = self._progress.load(project.id)
            percent = StitchProgress(chart, done).count_all().percent
            if ProjectSummary(project, percent).status == ProjectStatus.COMPLETED:
                continue
            setup = project.fabric_setup or default
            need = skein_need(stitches_left(chart, done), setup, factor)
            # With nothing done, every color of the chart is still to stitch.
            used = frozenset(
                color.thread for color in colors_left(chart) if color.thread
            )
            left = colors_left(chart, done)
            needs.append(ProjectNeed(project, need, left, used))
        return needs
