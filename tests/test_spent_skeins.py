"""Skeins spent and what they teach the estimate (RF56), all invented."""

from collections.abc import Iterator
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import pytest

from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.spent_skeins import ManageSpentSkeins
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.grid import Grid
from tramatrack.domain.skeins_needed import ColorStitches, skein_need
from tramatrack.domain.spent_skeins import (
    SpentReport,
    adjustment_factor,
    change_spent,
    prefill,
    spent_report,
)
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_spent_repository import SqliteSpentRepository
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository

RED = ("anchor", "901")
BLUE = ("anchor", "902")


def test_the_factor_adds_up_every_project() -> None:
    assert adjustment_factor([]) == 1
    assert adjustment_factor([SpentReport(8, 10)]) == Fraction(4, 5)
    assert adjustment_factor([SpentReport(8, 10), SpentReport(12, 10)]) == 1
    # Nothing spent says nothing, instead of asking for no thread at all.
    assert adjustment_factor([SpentReport(0, 10), SpentReport(3, 0)]) == 1


def test_only_the_colors_informed_are_compared() -> None:
    report = spent_report({RED: 3, BLUE: 9}, {RED: 4, BLUE: 2}, [RED])

    assert report == SpentReport(3, 4)
    assert spent_report({RED: 3}, {}, [RED]) == SpentReport(0, 0)


def test_the_estimate_asks_for_the_adjusted_share() -> None:
    stitches = [ColorStitches(RED, Fraction(17500))]
    setup = FabricSetup(14, 2)

    assert skein_need(stitches, setup).total == 12
    assert skein_need(stitches, setup, Fraction(1, 2)).total == 6


def test_the_window_starts_filled() -> None:
    assert prefill(2, 5, completed=False, informed=False) == 2
    assert prefill(0, 5, completed=False, informed=False) == 0
    assert prefill(2, 5, completed=True, informed=False) == 3
    assert prefill(0, 5, completed=True, informed=False) == 5
    assert prefill(2, 5, completed=True, informed=True) == 2


def test_a_spent_skein_leaves_the_stash_and_undo_gives_it_back() -> None:
    records, stock = change_spent((), 1, Stock(2, 1), take=True)
    assert (records, stock) == ((True,), Stock(1, 1))

    assert change_spent(records, 0, stock, take=True) == ((), Stock(2, 1))


def test_the_stash_never_goes_below_zero() -> None:
    records, stock = change_spent((), 3, Stock(1), take=True)
    assert (records, stock) == ((True, False, False), Stock(0))

    # The ones the stash did not have give nothing back.
    records, stock = change_spent(records, 1, stock, take=True)
    assert (records, stock) == ((True,), Stock(0))
    assert change_spent(records, 0, stock, take=True) == ((), Stock(1))


def test_without_taking_only_the_record_changes() -> None:
    records, stock = change_spent((True,), 3, Stock(4), take=False)

    assert (records, stock) == ((True, False, False), Stock(4))


RED_THREAD = Thread("Anchor", "00901", (180, 40, 40))
BLUE_THREAD = Thread("Anchor", "00902", (40, 40, 180))


class App:
    """The use cases on a database of their own."""

    def __init__(self, database: Database) -> None:
        self.projects = SqliteProjectRepository(database)
        self.charts = SqliteChartRepository(database)
        self.progress = SqliteProgressRepository(database)
        self.spent = SqliteSpentRepository(database)
        self.stash = SqliteStashRepository(database)
        self.threads = SqliteThreadRepository(database)
        self.threads.replace_all([RED_THREAD, BLUE_THREAD])
        self.manage = ManageSpentSkeins(
            self.projects,
            self.charts,
            self.progress,
            self.spent,
            self.stash,
            self.threads,
            FabricSetup,
        )

    def add(self, name: str, rows: int = 100, *, finished: bool = False) -> int:
        """Add a project of 100 stitches a row, half red and half blue.

        With 14 count and 2 strands, 100 rows are 3.43 skeins of each, so
        4 of each are estimated.
        """
        project_id = self.projects.add(name, datetime.now(UTC)).id
        colors = (
            ChartColor("Vermelho", (1, 2, 3), "r", "Anchor", "901"),
            ChartColor("Azul", (3, 2, 1), "b", "Anchor", "902"),
            ChartColor("Sem linha", (9, 9, 9), "s"),
        )
        row = (0,) * 50 + (1,) * 50
        grid = Grid(100, rows, (0, 0), (1, 0), (1, 1), (0, 1))
        cells = (row,) * (rows - 1) + ((0,) * 50 + (1,) * 49 + (2,),)
        self.charts.save(project_id, StitchChart(grid, colors, cells))
        if finished:
            done = [(r, c) for r in range(rows) for c in range(100)]
            self.progress.apply(project_id, done, [])
        return project_id


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield App(database)


def test_recording_while_embroidering_moves_the_stash_at_once(app: App) -> None:
    project_id = app.add("Rosa")
    app.stash.save(RED, Stock(1))

    assert app.manage.add(project_id, RED_THREAD, 1) == (1, Stock(0))
    assert app.manage.add(project_id, RED_THREAD, 1) == (2, Stock(0))
    assert app.manage.add(project_id, RED_THREAD, -1) == (1, Stock(0))
    assert app.manage.add(project_id, RED_THREAD, -1) == (0, Stock(1))
    assert app.manage.add(project_id, RED_THREAD, -1) == (0, Stock(1))


def test_the_sheet_of_a_project(app: App) -> None:
    project_id = app.add("Rosa")
    app.manage.add(project_id, RED_THREAD, 2)

    sheet = app.manage.sheet(project_id)
    assert sheet is not None
    assert [(c.estimate, c.value) for c in sheet.colors] == [(4, 2), (4, 0)]
    assert sheet.left_out == ("Sem linha",)
    assert (sheet.completed, sheet.informed, sheet.recorded) == (False, False, True)

    app.progress.apply(project_id, [(r, c) for r in range(100) for c in range(100)], [])
    finished = app.manage.sheet(project_id)
    assert finished is not None
    assert [c.value for c in finished.colors] == [3, 4]


def test_informing_takes_only_what_was_not_recorded(app: App) -> None:
    project_id = app.add("Rosa", finished=True)
    app.stash.save(RED, Stock(10))
    app.stash.save(BLUE, Stock(2))
    app.manage.add(project_id, RED_THREAD, 2)

    app.manage.inform(project_id, {RED_THREAD: 3, BLUE_THREAD: 4}, take=True)

    assert app.stash.load() == {RED: Stock(7)}
    assert app.spent.informed(project_id) == {RED, BLUE}
    # Saving the same numbers again changes nothing.
    app.manage.inform(project_id, {RED_THREAD: 3, BLUE_THREAD: 4}, take=True)
    assert app.stash.load() == {RED: Stock(7)}


def test_informing_can_leave_the_stash_alone(app: App) -> None:
    project_id = app.add("Rosa", finished=True)
    app.stash.save(RED, Stock(10))

    app.manage.inform(project_id, {RED_THREAD: 3}, take=False)

    assert app.stash.load() == {RED: Stock(10)}


def test_only_finished_informed_projects_adjust_the_estimate(app: App) -> None:
    open_one = app.add("Aberto")
    app.manage.add(open_one, RED_THREAD, 1)
    app.manage.inform(open_one, {RED_THREAD: 1}, take=False)
    skipped = app.add("Pulado", finished=True)
    app.manage.add(skipped, RED_THREAD, 1)
    assert app.manage.adjustment() == 1

    done = app.add("Pronto", finished=True)
    app.manage.inform(done, {RED_THREAD: 2, BLUE_THREAD: 2}, take=False)
    assert app.manage.adjustment() == Fraction(1, 2)
    # The factor is learned against the estimate without it: no compounding.
    app.manage.inform(done, {RED_THREAD: 2, BLUE_THREAD: 2}, take=False)
    assert app.manage.adjustment() == Fraction(1, 2)

    counter = CountSkeinsNeeded(
        app.projects, app.charts, app.progress, FabricSetup, app.manage.adjustment
    )
    needs = {item.project.name: item.need.total for item in counter.run()}
    assert needs["Aberto"] == 5

    app.projects.move_to_trash(done, datetime.now(UTC))
    assert app.manage.adjustment() == 1


def test_a_duplicate_starts_with_nothing_spent(app: App) -> None:
    project_id = app.add("Rosa", finished=True)
    app.manage.inform(project_id, {RED_THREAD: 2}, take=False)

    copy = app.projects.duplicate(project_id, "Cópia", datetime.now(UTC), True)

    assert app.spent.load(copy.id) == {}
    assert app.spent.informed(copy.id) == frozenset()
    app.projects.remove(project_id)
    assert app.spent.load(project_id) == {}
