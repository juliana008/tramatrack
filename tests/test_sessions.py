from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.charts import OpenChart
from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import ManageProjects
from tramatrack.application.sessions import TimeSession
from tramatrack.domain.grid import Grid
from tramatrack.domain.history import SessionHistory
from tramatrack.domain.progress import StitchCount
from tramatrack.domain.session import EmbroiderySession
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_session_repository import (
    SqliteSessionRepository,
)
from tramatrack.ui.history_chart import HistoryChart, axis_top, tenths_text
from tramatrack.ui.history_page import HistoryPage
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.session_popup import session_text

NOW = datetime(2026, 12, 24, 14, 5, tzinfo=UTC)
CHART = StitchChart(
    Grid(2, 1, (0, 0), (2, 0), (2, 1), (0, 1)),
    (ChartColor("Vermelho", (179, 38, 46), "♥"),),
    ((0, 0),),
)


def minutes(count: float) -> timedelta:
    return timedelta(minutes=count)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, count: float) -> None:
        self.now += minutes(count)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "t.db") as database:
        yield database


@pytest.fixture
def repository(database: Database) -> SqliteSessionRepository:
    return SqliteSessionRepository(database)


@pytest.fixture
def project_id(database: Database) -> int:
    project = SqliteProjectRepository(database).add("A", NOW)
    SqliteChartRepository(database).save(project.id, CHART)
    return project.id


def test_pauses_do_not_count() -> None:
    session = EmbroiderySession.start(NOW).pause(NOW + minutes(10))
    assert not session.running
    assert session.duration(NOW + minutes(30)) == minutes(10)

    session = session.resume(NOW + minutes(30))
    assert session.running
    assert session.duration(NOW + minutes(35)) == minutes(15)


def test_pausing_or_resuming_twice_changes_no_time() -> None:
    session = EmbroiderySession.start(NOW)
    session = session.resume(NOW + minutes(5)).pause(NOW + minutes(10))
    session = session.pause(NOW + minutes(20))

    assert session.counted == minutes(10)
    assert session.ended_at == NOW + minutes(20)


def test_a_clock_set_back_takes_no_time_away() -> None:
    session = EmbroiderySession.start(NOW).reach(NOW + minutes(10))
    session = session.reach(NOW - minutes(60))

    assert session.duration(NOW - minutes(60)) == minutes(10)
    assert session.ended_at == NOW + minutes(10)


def test_a_session_is_saved_with_its_pause(
    repository: SqliteSessionRepository, project_id: int, clock: Clock
) -> None:
    timer = TimeSession(repository, clock)
    timer.start(project_id)
    clock.advance(10)
    timer.pause()
    clock.advance(5)
    timer.resume()
    clock.advance(1)
    timer.end()

    assert timer.current is None
    assert repository.list(project_id) == [
        EmbroiderySession(NOW, NOW + minutes(16), minutes(11))
    ]


def test_saving_keeps_the_time_so_far_and_goes_on(
    repository: SqliteSessionRepository, project_id: int, clock: Clock
) -> None:
    timer = TimeSession(repository, clock)
    timer.start(project_id)
    clock.advance(3)
    timer.save()

    assert repository.list(project_id)[0].counted == minutes(3)
    assert timer.current is not None
    assert timer.current.running


def test_starting_ends_the_earlier_session(
    repository: SqliteSessionRepository, project_id: int, clock: Clock
) -> None:
    timer = TimeSession(repository, clock)
    timer.start(project_id)
    clock.advance(2)
    timer.start(project_id)

    assert [s.counted for s in repository.list(project_id)] == [
        minutes(2),
        minutes(0),
    ]


def test_without_a_session_nothing_happens(
    repository: SqliteSessionRepository, project_id: int
) -> None:
    timer = TimeSession(repository)
    timer.pause()
    timer.resume()
    timer.save()
    timer.end()

    assert repository.list(project_id) == []


def test_stitches_are_counted_by_color_since_the_session_started(
    repository: SqliteSessionRepository, project_id: int, clock: Clock
) -> None:
    timer = TimeSession(repository, clock)
    timer.start(project_id, {0: 5, 1: 2})
    timer.count({0: 8, 1: 1, 2: 4})

    assert timer.current is not None
    assert timer.current.stitches == {0: 3, 1: -1, 2: 4}
    assert timer.current.stitch_count == 6
    assert repository.list(project_id)[0].stitches == {0: 3, 1: -1, 2: 4}

    timer.count({0: 5, 1: 2})
    timer.end()

    assert repository.list(project_id)[0].stitches == {}


def test_the_history_has_every_session_with_the_open_one_up_to_now(
    repository: SqliteSessionRepository, project_id: int, clock: Clock
) -> None:
    timer = TimeSession(repository, clock)
    timer.start(project_id)
    timer.count({0: 2})
    clock.advance(10)
    timer.start(project_id)
    clock.advance(5)

    history = timer.history(project_id)

    assert [s.counted for s in history.sessions] == [minutes(10), minutes(5)]
    assert [s.stitch_count for s in history.sessions] == [2, 0]
    assert history.time == minutes(15)


def test_the_average_skips_sessions_without_stitches_and_rounds_halves_up() -> None:
    sessions = tuple(
        EmbroiderySession(NOW, NOW, stitches={0: count}) for count in (2, 3, -4, 0)
    )

    assert SessionHistory(sessions).average_stitches == 3
    assert SessionHistory().average_stitches == 0
    assert SessionHistory().time == timedelta()


def test_removing_the_project_removes_its_sessions(
    database: Database, repository: SqliteSessionRepository, project_id: int
) -> None:
    repository.add(project_id, EmbroiderySession.start(NOW).count({}, {0: 1}))
    SqliteProjectRepository(database).remove(project_id)

    assert repository.list(project_id) == []


@pytest.fixture
def window(
    qapp: QApplication,
    database: Database,
    repository: SqliteSessionRepository,
    project_id: int,
    clock: Clock,
    tmp_path: Path,
) -> MainWindow:
    projects = SqliteProjectRepository(database)
    window = MainWindow(
        ManageProjects(projects, ProjectChartFiles(DataFolder(tmp_path))),
        ManageFolders(SqliteFolderRepository(database), projects),
        chart_opener=OpenChart(SqliteChartRepository(database)),
        session_timer=TimeSession(repository, clock),
    )
    window._open_project(project_id)  # noqa: SLF001
    clock.advance(7)
    return window


def test_going_back_to_projects_ends_the_session(
    window: MainWindow, repository: SqliteSessionRepository, project_id: int
) -> None:
    window.project_page.projects_button.click()

    assert [s.counted for s in repository.list(project_id)] == [minutes(7)]
    assert not window._session_save_timer.isActive()  # noqa: SLF001


def test_closing_the_window_ends_the_session(
    window: MainWindow, repository: SqliteSessionRepository, project_id: int
) -> None:
    window.close()

    assert [s.counted for s in repository.list(project_id)] == [minutes(7)]


def test_history_and_threads_keep_the_session_until_the_project_is_left(
    window: MainWindow,
    repository: SqliteSessionRepository,
    project_id: int,
    clock: Clock,
) -> None:
    window.project_page.history_button.click()
    window.history_page.back_button.click()
    window.project_page.threads_button.click()
    clock.advance(1)
    # Opening the history saved the time so far; the session goes on.
    assert repository.list(project_id)[0].counted == minutes(7)

    window.sidebar.buttons[Screen.PROJECTS].click()

    assert [s.counted for s in repository.list(project_id)] == [minutes(8)]


def test_the_open_session_is_saved_from_time_to_time(
    window: MainWindow, repository: SqliteSessionRepository, project_id: int
) -> None:
    assert window._session_save_timer.isActive()  # noqa: SLF001

    window._session_save_timer.timeout.emit()  # noqa: SLF001

    assert repository.list(project_id)[0].counted == minutes(7)


def _click_first_stitch(window: MainWindow) -> None:
    view = window.project_page.chart_view
    QTest.mouseClick(
        view.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        view.cell_rect(0, 0).center().toPoint(),
    )


def test_the_footer_button_pauses_and_resumes(
    window: MainWindow,
    repository: SqliteSessionRepository,
    project_id: int,
    clock: Clock,
) -> None:
    page = window.project_page
    assert not page.pause_button.isHidden()
    assert page.pause_button.text() == "Pausar"
    assert page.paused_label.isHidden()

    page.pause_button.click()
    assert page.pause_button.text() == "Retomar"
    assert page.paused_label.text() == "Sessão pausada"
    assert not page.paused_label.isHidden()

    clock.advance(30)
    page.pause_button.click()
    assert page.pause_button.text() == "Pausar"
    assert page.paused_label.isHidden()

    clock.advance(2)
    page.projects_button.click()
    assert repository.list(project_id)[0].counted == minutes(9)


def test_marking_a_stitch_resumes_a_paused_session(
    window: MainWindow,
    repository: SqliteSessionRepository,
    project_id: int,
    clock: Clock,
) -> None:
    page = window.project_page
    page.pause_button.click()
    clock.advance(30)
    _click_first_stitch(window)

    progress = page.chart_view.progress
    assert progress is not None
    assert progress.is_done(0, 0)
    assert page.pause_button.text() == "Pausar"
    assert page.paused_label.isHidden()

    clock.advance(1)
    page.projects_button.click()
    assert repository.list(project_id)[0].counted == minutes(8)


def test_a_project_opened_again_is_not_paused(
    window: MainWindow, project_id: int
) -> None:
    page = window.project_page
    page.pause_button.click()
    page.projects_button.click()
    window._open_project(project_id)  # noqa: SLF001

    assert page.pause_button.text() == "Pausar"
    assert page.paused_label.isHidden()


def test_without_a_session_there_is_no_pause_button(qapp: QApplication) -> None:
    window = MainWindow()

    assert window.project_page.pause_button.isHidden()
    assert window.project_page.paused_label.isHidden()


def test_marking_and_undoing_count_in_the_session(
    window: MainWindow, repository: SqliteSessionRepository, project_id: int
) -> None:
    _click_first_stitch(window)
    assert repository.list(project_id)[0].stitches == {0: 1}

    window.project_page.undo_button.click()
    assert repository.list(project_id)[0].stitches == {}


def test_the_session_text_shows_hours_and_never_negative_stitches() -> None:
    assert session_text(minutes(0.9), 1) == "Sessão atual: 0 min · 1 ponto"
    assert session_text(minutes(65), -3) == "Sessão atual: 1 h 5 min · 0 pontos"


def test_the_footer_shows_the_time_and_stitches_of_the_session(
    window: MainWindow,
) -> None:
    page = window.project_page
    window._session_refresh_timer.timeout.emit()  # noqa: SLF001
    assert page.session_button.text() == "Sessão atual: 7 min · 0 pontos"

    _click_first_stitch(window)
    assert page.session_button.text() == "Sessão atual: 7 min · 1 ponto"

    page.projects_button.click()
    assert page.session_button.isHidden()
    assert not window._session_refresh_timer.isActive()  # noqa: SLF001


def test_clicking_the_session_text_lists_the_stitches_of_each_color(
    window: MainWindow,
) -> None:
    page = window.project_page
    page.session_button.click()
    assert page.session_popup is not None
    assert page.session_popup.rows == []
    page.session_popup.close()

    _click_first_stitch(window)
    page.session_button.click()

    assert page.session_popup.rows == [("Vermelho", "1 ponto")]
    assert page.session_popup.isVisible()
    page.session_popup.close()


def test_the_history_page_shows_only_sessions_with_stitches(
    qapp: QApplication,
) -> None:
    sessions = tuple(
        EmbroiderySession(
            NOW + timedelta(days=day),
            NOW + timedelta(days=day),
            counted=minutes(20),
            stitches={0: count} if count else {},
        )
        for day, count in enumerate((3, 0, 6, 8, 5, 1))
    )
    page = HistoryPage()
    today = (NOW + timedelta(days=5)).date()

    page.show_history("Flor", SessionHistory(sessions), today, UTC)

    days = [f"{NOW + timedelta(days=day):%d/%m}" for day in range(6)]
    assert page.title_label.text() == "Flor · Histórico"
    assert [bar.stitches for bar in page.chart.values] == [3, 6, 8, 5, 1]
    assert page.recent_rows == [
        (f"{days[5]} (hoje)", "20 min", "1 ponto"),
        (days[4], "20 min", "5 pontos"),
        (days[3], "20 min", "8 pontos"),
        (days[2], "20 min", "6 pontos"),
    ]
    assert page.average_label.text() == "5 pontos"
    assert page.time_label.text() == "2 h 0 min"
    assert page.session_label.text() == f"{days[5]}: 1 ponto em 20 min"


def test_the_session_chart_scrolls_and_describes_the_session_under_the_pointer(
    qapp: QApplication,
) -> None:
    sessions = tuple(
        EmbroiderySession(NOW, NOW, counted=minutes(1), stitches={0: count})
        for count in range(1, 31)
    )
    page = HistoryPage()
    page.resize(1366, 768)
    page.show()
    page.show_history("Flor", SessionHistory(sessions), NOW.date(), UTC)
    chart = page.chart
    scroll = chart.horizontalScrollBar()

    assert scroll.maximum() > 0
    assert scroll.value() == scroll.maximum()

    scroll.setValue(0)
    point = chart.bar_rect(1).center()
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        point,
        chart.viewport().mapToGlobal(point),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(chart.viewport(), move)

    assert page.session_label.text() == f"{NOW:%d/%m}: 2 pontos em 1 min"
    assert not chart.grab().isNull()


def test_the_stitches_of_the_sessions_of_a_day_are_added() -> None:
    history = SessionHistory(
        tuple(
            EmbroiderySession(
                NOW + timedelta(days=day), NOW + timedelta(days=day), stitches={0: n}
            )
            for day, n in ((0, 3), (0, 4), (1, -2), (2, 5))
        )
    )

    assert history.stitches_by_day(UTC) == (
        (NOW.date(), 7),
        ((NOW + timedelta(days=2)).date(), 5),
    )


def test_the_progress_curve_ends_at_the_stitches_done_now() -> None:
    history = SessionHistory(
        tuple(
            EmbroiderySession(NOW, NOW, stitches={0: count})
            for count in (3, -1, 4, 0, 5, -2)
        )
    )

    assert history.done_after(20) == (12, 15, 20)
    assert history.done_after(2) == (0, 0, 2)
    assert SessionHistory().done_after(20) == ()


def _move_to(chart: HistoryChart, point: QPointF) -> None:
    move = QMouseEvent(
        QEvent.Type.MouseMove,
        point,
        chart.viewport().mapToGlobal(point),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    QApplication.sendEvent(chart.viewport(), move)


def test_both_charts_scroll_and_highlight_the_same_session(
    qapp: QApplication,
) -> None:
    sessions = tuple(
        EmbroiderySession(NOW, NOW, counted=minutes(1), stitches={0: 2})
        for _ in range(30)
    )
    page = HistoryPage()
    page.resize(1366, 768)
    page.show()
    page.show_history(
        "Flor", SessionHistory(sessions), NOW.date(), UTC, StitchCount(68, 420)
    )
    bars, curve = (
        page.chart.horizontalScrollBar(),
        page.percent_chart.horizontalScrollBar(),
    )
    day = f"{NOW:%d/%m}"

    assert curve.value() == bars.value() == bars.maximum() > 0
    assert page.share_label.text() == f"Até {day}: 16%"

    bars.setValue(0)
    assert curve.value() == 0
    _move_to(page.percent_chart, page.percent_chart.point(1))

    assert page.chart.current == page.percent_chart.current == 1
    assert page.share_label.text() == f"Até {day}: 2%"
    assert page.session_label.text() == f"{day}: 2 pontos em 1 min"
    assert not page.percent_chart.grab().isNull()

    curve.setValue(curve.maximum())
    assert bars.value() == bars.maximum()
    page.resize(1100, 768)
    QApplication.processEvents()
    assert curve.value() == bars.value() == bars.maximum()


def test_the_percent_chart_goes_from_0_to_100(qapp: QApplication) -> None:
    sessions = tuple(
        EmbroiderySession(NOW, NOW, counted=minutes(1), stitches={0: 21})
        for _ in range(2)
    )
    page = HistoryPage()
    page.resize(1366, 768)
    page.show()

    page.show_history(
        "Flor", SessionHistory(sessions), NOW.date(), UTC, StitchCount(84, 420)
    )

    chart = page.percent_chart
    assert [value.stitches for value in chart.values] == [15, 20]
    assert chart.height_of(100) < chart.height_of(50) < chart.height_of(0)
    assert page.share_label.text() == f"Até {NOW:%d/%m}: 20%"
    assert not chart.grab().isNull()


def test_the_daily_chart_shows_what_was_done_on_each_day(qapp: QApplication) -> None:
    sessions = tuple(
        EmbroiderySession(
            NOW + timedelta(days=day),
            NOW + timedelta(days=day),
            counted=minutes(1),
            stitches={0: count},
        )
        for day, count in ((0, 10), (0, 11), (1, 1))
    )
    page = HistoryPage()
    page.resize(1366, 768)
    page.show()

    page.show_history(
        "Flor", SessionHistory(sessions), NOW.date(), UTC, StitchCount(84, 4200)
    )

    chart = page.daily_chart
    first, second = f"{NOW:%d/%m}", f"{NOW + timedelta(days=1):%d/%m}"
    assert [(value.day, value.stitches) for value in chart.values] == [
        (first, 5),
        (second, 0),
    ]
    assert page.daily_label.text() == f"{second}: menos de 0,1% (1 ponto)"

    _move_to(chart, chart.bar_rect(0).center())

    assert page.daily_label.text() == f"{first}: 0,5% (21 pontos)"
    assert page.chart.current == page.percent_chart.current == 1
    assert chart.current == 0
    assert not chart.grab().isNull()

    _move_to(page.chart, page.chart.bar_rect(2).center())

    assert chart.current == 1


@pytest.mark.parametrize(
    ("tenths", "text"), [(0, "0%"), (5, "0,5%"), (20, "2%"), (125, "12,5%")]
)
def test_a_percent_in_tenths_has_a_decimal_only_when_needed(
    tenths: int, text: str
) -> None:
    assert tenths_text(tenths) == text


def test_an_empty_history_has_no_bars(qapp: QApplication) -> None:
    page = HistoryPage()

    assert page.chart.values == ()
    assert page.recent_rows == []
    assert page.session_label.text() == ""
    assert page.average_label.text() == "0 pontos"
    assert not page.chart.grab().isNull()
    page.show_history("Flor", SessionHistory(), NOW.date(), UTC, StitchCount(1, 4))
    assert page.share_label.text() == page.daily_label.text() == ""
    assert not page.percent_chart.grab().isNull()
    assert not page.daily_chart.grab().isNull()


def test_the_history_button_shows_the_open_session(window: MainWindow) -> None:
    _click_first_stitch(window)

    window.project_page.history_button.click()

    assert window.current_screen is Screen.HISTORY
    assert [bar.stitches for bar in window.history_page.chart.values] == [1]
    assert window.history_page.time_label.text() == "7 min"
    progress = window.project_page.chart_view.progress
    assert progress is not None
    total = progress.count_all().total
    assert window.history_page.done_label.text() == f"1 de {total} pontos"


def test_the_summary_shows_the_stitches_of_the_chart_and_the_missing_ones(
    qapp: QApplication,
) -> None:
    page = HistoryPage()

    page.show_history("Flor", SessionHistory(), NOW.date(), UTC, StitchCount(68, 420))

    assert page.percent_label.text() == "16%"
    assert page.progress_bar.value() == 16
    assert page.done_label.text() == "68 de 420 pontos"
    assert page.missing_label.text() == "352 pontos"
    assert not page.progress_block.isHidden()
    assert not page.missing_row.isHidden()


def test_the_summary_has_no_progress_without_a_chart(qapp: QApplication) -> None:
    page = HistoryPage()

    assert page.progress_block.isHidden()
    assert page.missing_row.isHidden()
    assert page.percent_section.isHidden()
    assert page.daily_section.isHidden()


@pytest.mark.parametrize(
    ("largest", "top"), [(0, 10), (10, 10), (11, 20), (21, 50), (51, 100), (101, 200)]
)
def test_the_axis_ends_at_a_round_number(largest: int, top: int) -> None:
    assert axis_top(largest) == top
