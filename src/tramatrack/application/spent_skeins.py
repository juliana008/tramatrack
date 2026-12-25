"""Use cases for the skeins spent on a project (RF56)."""

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction

from tramatrack.application.ports import (
    ChartRepository,
    ProgressRepository,
    ProjectRepository,
    SpentRepository,
    StashRepository,
    ThreadRepository,
)
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.project import Project
from tramatrack.domain.skeins_needed import colors_left, skein_need, stitches_left
from tramatrack.domain.spent_skeins import (
    adjustment_factor,
    change_spent,
    prefill,
    spent_report,
)
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.threads import ANCHOR, Thread, ThreadKey, thread_key


@dataclass(frozen=True)
class SpentColor:
    """One color of the window of skeins spent.

    Attributes:
        thread: The catalog thread.
        estimate: Whole skeins the app estimates for the whole chart.
        value: Number the window starts with.
        stock: What the person has of the color.
    """

    thread: Thread
    estimate: int
    value: int
    stock: Stock


@dataclass(frozen=True)
class SpentSheet:
    """What the window of skeins spent shows of a project.

    Attributes:
        project: The project.
        colors: The colors, in the order of the catalog.
        left_out: Names of the colors of the chart with no catalog thread.
        completed: Whether the chart is finished.
        informed: Whether the person already confirmed it.
        recorded: Whether any skein was recorded.
    """

    project: Project
    colors: tuple[SpentColor, ...]
    left_out: tuple[str, ...]
    completed: bool
    informed: bool
    recorded: bool


class ManageSpentSkeins:
    """Record the skeins spent and learn from the finished projects."""

    def __init__(
        self,
        projects: ProjectRepository,
        charts: ChartRepository,
        progress: ProgressRepository,
        spent: SpentRepository,
        stash: StashRepository,
        threads: ThreadRepository,
        default_setup: Callable[[], FabricSetup],
    ) -> None:
        """Build the use cases.

        Args:
            projects: Where the projects are saved.
            charts: Where the charts are saved.
            progress: Where the stitches done are saved.
            spent: Where the skeins spent are saved.
            stash: Where the skeins the person has are saved.
            threads: The threads of the catalog.
            default_setup: Gives the fabric and strands of the projects that
                have none of their own.
        """
        self._projects = projects
        self._charts = charts
        self._progress = progress
        self._spent = spent
        self._stash = stash
        self._threads = threads
        self._default_setup = default_setup

    def adjustment(self) -> Fraction:
        """Return what the estimates are multiplied by.

        Only finished projects the person informed count, outside the trash.
        Each is compared with its estimate without adjustment, so the factor
        does not compound.
        """
        default = self._default_setup()
        reports = []
        for project in self._projects.list_outside_trash():
            informed = self._spent.informed(project.id)
            if not informed:
                continue
            chart = self._charts.load(project.id)
            if chart is None or not self._is_finished(project.id, chart):
                continue
            estimate = _estimate(chart, project.fabric_setup or default, Fraction(1))
            records = self._spent.load(project.id)
            counts = {key: len(flags) for key, flags in records.items()}
            reports.append(spent_report(counts, estimate, informed))
        return adjustment_factor(reports)

    def sheet(self, project_id: int) -> SpentSheet | None:
        """Return the colors of a project, ready to be shown.

        Args:
            project_id: Identifier of the project.

        Returns:
            The sheet, or None when there is no project or it has no chart.
        """
        project = self._projects.get(project_id)
        chart = self._charts.load(project_id)
        if project is None or chart is None:
            return None
        setup = project.fabric_setup or self._default_setup()
        estimate = _estimate(chart, setup, self.adjustment())
        records = self._spent.load(project_id)
        informed = bool(self._spent.informed(project_id))
        completed = self._is_finished(project_id, chart)
        stash = self._stash.load()
        colors = []
        known = set()
        anchor = [item for item in self._threads.list() if item.brand == ANCHOR]
        for thread in anchor:
            key = thread_key(thread.brand, thread.code)
            known.add(key)
            if key not in estimate and key not in records:
                continue
            asked = estimate.get(key, 0)
            value = prefill(
                len(records.get(key, ())),
                asked,
                completed=completed,
                informed=informed,
            )
            colors.append(SpentColor(thread, asked, value, stash.get(key, Stock())))
        left_out = tuple(
            color.name for color in colors_left(chart) if color.thread not in known
        )
        return SpentSheet(
            project, tuple(colors), left_out, completed, informed, bool(records)
        )

    def add(self, project_id: int, thread: Thread, skeins: int) -> tuple[int, Stock]:
        """Record skeins spent while embroidering, or undo them when negative.

        Each one leaves the stash at once, and undoing gives it back.

        Args:
            project_id: Identifier of the project.
            thread: The thread.
            skeins: How many to add.

        Returns:
            The skeins spent of the thread and its stock now.
        """
        key = thread_key(thread.brand, thread.code)
        old = self._spent.load(project_id).get(key, ())
        stock = self._stash.load().get(key, Stock())
        records, stock = change_spent(old, len(old) + skeins, stock, take=True)
        self._spent.save(project_id, {key: records}, {key: stock})
        return len(records), stock

    def inform(
        self, project_id: int, counts: Mapping[Thread, int], *, take: bool
    ) -> None:
        """Confirm the skeins spent of each color of a project.

        What was already recorded is not taken from the stash again.

        Args:
            project_id: Identifier of the project.
            counts: Skeins spent of each thread shown to the person.
            take: Whether the ones not recorded yet leave the stash.
        """
        old = self._spent.load(project_id)
        stash = self._stash.load()
        records = {}
        stocks = {}
        for thread, wanted in counts.items():
            key = thread_key(thread.brand, thread.code)
            records[key], stocks[key] = change_spent(
                old.get(key, ()), wanted, stash.get(key, Stock()), take=take
            )
        self._spent.save(project_id, records, stocks, informed=tuple(records))

    def _is_finished(self, project_id: int, chart: StitchChart) -> bool:
        count = StitchProgress(chart, self._progress.load(project_id)).count_all()
        return count.total > 0 and count.done == count.total


def _estimate(
    chart: StitchChart, setup: FabricSetup, factor: Fraction
) -> dict[ThreadKey, int]:
    """Return the whole skeins of each thread for the whole chart."""
    need = skein_need(stitches_left(chart), setup, factor)
    return {key: math.ceil(skeins) for key, skeins in need.by_thread.items()}
