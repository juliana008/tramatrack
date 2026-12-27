"""Skeins spent and what they teach the estimate (RF56), all invented."""

from collections.abc import Iterator
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.charts import OpenChart
from tramatrack.application.folders import ManageFolders
from tramatrack.application.progress import KeepProgress
from tramatrack.application.projects import ManageProjects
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
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_spent_repository import SqliteSpentRepository
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.spent_dialog import SpentDialog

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


def test_a_color_left_at_zero_is_not_compared() -> None:
    report = spent_report({RED: 3, BLUE: 0}, {RED: 4, BLUE: 2}, [RED, BLUE])

    assert report == SpentReport(3, 4)


def test_the_estimate_asks_for_the_adjusted_share() -> None:
    stitches = [ColorStitches(RED, Fraction(17500))]
    setup = FabricSetup(14, 2)

    assert skein_need(stitches, setup).total == 12
    assert skein_need(stitches, setup, Fraction(1, 2)).total == 6


def test_a_color_with_no_record_starts_at_zero() -> None:
    assert prefill(0, completed=False, informed=False) == 0
    assert prefill(0, completed=True, informed=False) == 0
    assert prefill(2, completed=False, informed=False) == 2
    assert prefill(2, completed=True, informed=False) == 3
    assert prefill(2, completed=True, informed=True) == 2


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
        self.database = database
        self.projects = SqliteProjectRepository(database)
        self.charts = SqliteChartRepository(database)
        self.progress = SqliteProgressRepository(database)
        self.spent = SqliteSpentRepository(database)
        self.stash = SqliteStashRepository(database)
        self.threads = SqliteThreadRepository(database)
        self.threads.replace_brands([RED_THREAD, BLUE_THREAD])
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
    assert [c.value for c in finished.colors] == [3, 0]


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


def _window(app: App, tmp_path: Path) -> MainWindow:
    manage = ManageProjects(app.projects, ProjectChartFiles(DataFolder(tmp_path)))
    window = MainWindow(
        manage,
        ManageFolders(SqliteFolderRepository(app.database), app.projects),
        chart_opener=OpenChart(app.charts),
        progress_keeper=KeepProgress(app.progress),
        spent_skeins=app.manage,
    )
    window.project_page.ask_leave_completed = (  # type: ignore[method-assign]
        lambda name, total: True
    )
    return window


def _mark_last(qapp: QApplication, window: MainWindow) -> None:
    view = window.project_page.chart_view
    assert view.progress is not None
    view.progress.toggle(99, 99)
    view.marked.emit()
    qapp.processEvents()


def _dialog(window: MainWindow) -> SpentDialog:
    assert window.spent_presenter is not None
    dialog = window.spent_presenter.dialog
    assert dialog is not None
    return dialog


def _counts(dialog: SpentDialog) -> list[str]:
    return [label.text() for label in dialog.count_labels]


def test_the_top_button_records_a_skein_at_once(
    qapp: QApplication, app: App, tmp_path: Path
) -> None:
    project_id = app.add("Rosa")
    app.stash.save(RED, Stock(2))
    window = _window(app, tmp_path)
    window._open_project(project_id)  # noqa: SLF001

    window.project_page.spent_button.click()
    dialog = _dialog(window)
    assert not dialog.save_button.isVisible()
    dialog.plus_buttons[0].click()
    assert _counts(dialog) == ["1", "0"]
    assert dialog.detail_labels[0].text() == "Estimativa: 4 · Em casa: 1"
    assert app.stash.load() == {RED: Stock(1)}

    dialog.minus_buttons[0].click()
    dialog.minus_buttons[0].click()
    assert _counts(dialog) == ["0", "0"]
    assert not dialog.minus_buttons[0].isEnabled()
    assert app.stash.load() == {RED: Stock(2)}
    dialog.close_button.click()
    window.close()


def test_finishing_asks_for_the_skeins_and_then_leaves(
    qapp: QApplication, app: App, tmp_path: Path
) -> None:
    project_id = app.add("Rosa", finished=True)
    app.progress.apply(project_id, [], [(99, 99)])
    app.stash.save(RED, Stock(9))
    app.manage.add(project_id, RED_THREAD, 1)
    window = _window(app, tmp_path)
    window._open_project(project_id)  # noqa: SLF001

    _mark_last(qapp, window)

    dialog = _dialog(window)
    assert _counts(dialog) == ["2", "0"]
    assert dialog.take_box.isChecked()
    assert dialog.close_button.text() == "Agora não"
    assert window.current_screen == Screen.PROJECT
    assert not dialog.minus_buttons[1].isEnabled()
    for _ in range(3):
        dialog.plus_buttons[1].click()
    # Nothing is saved before "Salvar".
    assert app.spent.informed(project_id) == frozenset()
    dialog.save_button.click()

    assert app.stash.load() == {RED: Stock(7)}
    assert app.spent.informed(project_id) == {RED, BLUE}
    assert window.current_screen == Screen.PROJECTS


def test_the_question_can_be_skipped_and_answered_from_the_card(
    qapp: QApplication, app: App, tmp_path: Path
) -> None:
    project_id = app.add("Rosa", finished=True)
    app.progress.apply(project_id, [], [(99, 99)])
    window = _window(app, tmp_path)
    window._open_project(project_id)  # noqa: SLF001
    _mark_last(qapp, window)

    _dialog(window).close_button.click()
    assert app.spent.informed(project_id) == frozenset()
    assert window.current_screen == Screen.PROJECTS

    (card,) = window.projects_page.cards
    menu = card.build_menu()
    next(a for a in menu.actions() if a.text() == "Meadas gastas").trigger()
    dialog = _dialog(window)
    assert _counts(dialog) == ["0", "0"]
    dialog.take_box.setChecked(False)
    dialog.save_button.click()

    assert app.spent.informed(project_id) == {RED, BLUE}
    window.close()
