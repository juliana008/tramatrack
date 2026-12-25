"""Chart colors linked to threads (RF20), with invented threads."""

from datetime import UTC, datetime
from pathlib import Path

from tramatrack.application.charts import ChangeChartThread
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors
from tramatrack.domain.grid import Grid
from tramatrack.domain.legend import LegendEntry
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import Thread, find_thread, nearest_threads
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import MIGRATIONS, Database
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)

WHITE = (255, 255, 255)
RED = (200, 30, 40)
SNOW = Thread("Anchor", "00901", (250, 250, 250))
BRICK = Thread("Anchor", "00902", (190, 40, 50))
NAVY = Thread("Anchor", "00046", (20, 30, 90))
THREADS = [NAVY, SNOW, BRICK]
FOUND = ChartColors((WHITE, RED), ((0, 0, 1), (0, 0, 0)))


def _chart(**line: str) -> StitchChart:
    grid = Grid(2, 1, (0, 0), (2, 0), (2, 1), (0, 1))
    colors = (ChartColor("Cor 1", RED, "a", **line), ChartColor("Cor 2", WHITE, "b"))
    return StitchChart(grid, colors, ((0, 1),))


def test_a_code_without_zeros_finds_the_thread_of_the_same_brand() -> None:
    assert find_thread(THREADS, "anchor", "46") == NAVY
    assert find_thread(THREADS, "DMC", "46") is None
    assert find_thread(THREADS, "Anchor", "460") is None


def test_nearest_threads_come_first() -> None:
    assert nearest_threads(THREADS, RED)[0] == BRICK
    assert nearest_threads(THREADS, WHITE)[0] == SNOW


def test_colors_without_a_code_get_the_nearest_thread_as_a_suggestion() -> None:
    colors = ColorList.of(FOUND).with_threads(THREADS)

    assert [(g.code, g.suggested) for g in colors.groups] == [
        ("00901", True),
        ("00902", True),
    ]


def test_the_code_of_the_legend_wins() -> None:
    legend = (
        LegendEntry(WHITE, "Anchor", "46"),
        LegendEntry(RED, "Madeira", "666"),
    )

    colors = ColorList.of(FOUND, legend).with_threads(THREADS)

    assert [(g.brand, g.code, g.suggested) for g in colors.groups] == [
        ("Anchor", "00046", False),
        ("Madeira", "666", False),
    ]


def test_without_a_catalog_nothing_is_suggested() -> None:
    colors = ColorList.of(FOUND)

    assert colors.with_threads([]) == colors


def test_a_chosen_thread_is_no_longer_a_suggestion() -> None:
    colors = ColorList.of(FOUND).with_threads(THREADS)

    chosen = colors.set_thread(1, NAVY)
    none = chosen.set_thread(1, None)

    assert (chosen.groups[1].code, chosen.groups[1].suggested) == ("00046", False)
    assert (none.groups[1].brand, none.groups[1].code) == ("", "")


def test_the_thread_of_a_merged_color_survives_the_split() -> None:
    merged = ColorList.of(FOUND).with_threads(THREADS).merge([0, 1])
    assert merged.groups[0].suggested

    split = merged.set_thread(0, NAVY).split(0)

    assert [(g.code, g.suggested) for g in split.groups] == [
        ("00046", False),
        ("00902", True),
    ]


def test_the_thread_of_a_saved_chart_is_changed_and_copied(tmp_path: Path) -> None:
    with Database.open(tmp_path / "t.db") as database:
        projects = SqliteProjectRepository(database)
        charts = SqliteChartRepository(database)
        project = projects.add("A", _now())
        charts.save(project.id, _chart(brand="Anchor", code="00901"))

        ChangeChartThread(charts).run(project.id, 1, BRICK)
        copy = projects.duplicate(project.id, "B", _now())

        saved = charts.load(copy.id)
    assert saved is not None
    assert [color.code for color in saved.colors] == ["00901", "00902"]


def test_charts_saved_before_keep_their_codes(tmp_path: Path) -> None:
    path = tmp_path / "t.db"
    with (
        Database.open(path, MIGRATIONS[:12]) as database,
        database.transaction() as conn,
    ):
        conn.execute(
            "INSERT INTO project (id, name, created_at) VALUES (1, 'A', ?)",
            (_now().isoformat(),),
        )
        conn.execute(
            "INSERT INTO chart VALUES (?, 1, 1, 0, 0, 1, 0, 1, 1, 0, 1, ?)",
            (1, b"\0\0"),
        )
        conn.execute(
            "INSERT INTO chart_color VALUES "
            "(?, 0, 'Cor 1', 1, 2, 3, 'a', 'DMC', '310', 0)",
            (1,),
        )

    with Database.open(path) as database:
        chart = SqliteChartRepository(database).load(1)

    assert chart is not None
    assert (chart.colors[0].code, chart.colors[0].suggested) == ("310", False)


def _now() -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC)
