from datetime import UTC, datetime

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

from tramatrack.domain.colors import HalfStitch
from tramatrack.domain.grid import Grid
from tramatrack.domain.project import Project
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.chart_preview import (
    ChartPreview,
    ChartPreviews,
    Thumbnail,
    preview_image,
)

FABRIC = ChartColor("Tecido", (250, 250, 250), "·", fabric=True)
RED = ChartColor("Vermelho", (200, 0, 0), "x")
BLUE = ChartColor("Azul", (0, 0, 200), "o")


def chart(halves: tuple[HalfStitch, ...] = ()) -> StitchChart:
    grid = Grid(2, 1, (0, 0), (20, 0), (20, 10), (0, 10))
    return StitchChart(grid, (FABRIC, RED, BLUE), ((1, 0),), halves)


def test_the_preview_has_the_color_of_each_cell() -> None:
    image = preview_image(chart())

    assert (image.width(), image.height()) == (2, 1)
    assert image.pixelColor(0, 0) == QColor(200, 0, 0)
    assert image.pixelColor(1, 0) == QColor(250, 250, 250)


def test_a_half_stitch_is_mixed_with_the_cell() -> None:
    image = preview_image(chart((HalfStitch(0, 0, 2),)))

    assert image.pixelColor(0, 0) == QColor(100, 0, 100)


def test_each_chart_is_loaded_once() -> None:
    loaded: list[int] = []

    def load(project_id: int) -> StitchChart:
        loaded.append(project_id)
        return chart()

    previews = ChartPreviews(load)
    project = Project(1, "Flor", datetime(2026, 1, 1, tzinfo=UTC))

    assert previews.of(project) is previews.of(project)
    assert loaded == [1]


def test_a_project_without_a_chart_has_no_preview() -> None:
    previews = ChartPreviews(lambda _: None)

    assert previews.of(Project(1, "x", datetime(2026, 1, 1, tzinfo=UTC))) is None


def test_the_thumbnail_draws_the_chart(qapp: QApplication) -> None:
    thumbnail = Thumbnail(ChartPreview(chart()))
    thumbnail.resize(160, 100)

    shown = thumbnail.grab().toImage()

    assert shown.pixelColor(40, 50) == QColor(200, 0, 0)
    assert shown.pixelColor(120, 50) == QColor(250, 250, 250)
