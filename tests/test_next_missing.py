from PySide6.QtCore import QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel

from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.screens import ProjectPage

COLORS = (
    ChartColor("Tecido", (251, 248, 243), "·", fabric=True),
    ChartColor("Vermelho", (163, 36, 43), "x"),
    ChartColor("Verde", (47, 93, 58), "o"),
)


def chart(rows: tuple[tuple[int, ...], ...] = ((0, 1, 2), (2, 1, 0))) -> StitchChart:
    cols = len(rows[0])
    grid = Grid(cols, len(rows), (0, 0), (cols, 0), (cols, len(rows)), (0, len(rows)))
    return StitchChart(grid, COLORS, rows)


def page(of: StitchChart) -> ProjectPage:
    project = ProjectPage()
    project.resize(1000, 700)
    project.show()
    project.show_chart(of)
    return project


def test_next_missing_goes_in_reading_order_and_starts_over() -> None:
    progress = StitchProgress(chart(), [(0, 2)])

    assert progress.next_missing() == (0, 1)
    assert progress.next_missing((0, 1)) == (1, 0)
    assert progress.next_missing((1, 1)) == (0, 1)
    assert progress.next_missing((0, 1), color=1) == (1, 1)
    assert progress.next_missing(color=2) == (1, 0)


def test_nothing_is_missing_on_a_finished_chart() -> None:
    progress = StitchProgress(chart(), [(0, 1), (0, 2), (1, 0), (1, 1)])

    assert progress.next_missing() is None
    assert progress.next_missing((0, 1)) is None


def test_key_p_shows_each_missing_stitch(qapp: QApplication) -> None:
    project = page(chart())

    QTest.keyClick(project.chart_view, Qt.Key.Key_P)

    assert project.chart_view.focused_cell == (0, 1)
    assert (
        project.hover_label.text()
        == "Próximo que falta: linha 1, coluna 2 · x Vermelho"
    )
    project.next_missing_button.click()
    assert project.chart_view.focused_cell == (0, 2)
    project.chart_view.fit()
    assert project.chart_view.focused_cell is None


def test_with_an_active_color_only_its_stitches_are_shown(
    qapp: QApplication,
) -> None:
    project = page(chart())
    project.color_cards.set_active(2)
    label = project.next_missing_button.findChild(QLabel)
    assert label is not None
    assert label.text() == "Próximo ponto que falta (verde)"

    project.next_missing_button.click()
    project.next_missing_button.click()
    assert project.chart_view.focused_cell == (1, 0)

    progress = project.chart_view.progress
    assert progress is not None
    progress.set_area((0, 0), (1, 2), True, 2)
    project.next_missing_button.click()
    assert project.chart_view.focused_cell is None
    assert project.hover_label.text() == "Não falta nenhum ponto desta cor."
    project.color_cards.set_active(None)
    assert label.text() == "Próximo ponto que falta"


def test_the_view_moves_to_a_stitch_out_of_sight(qapp: QApplication) -> None:
    rows = tuple(tuple([0] * 200) for _ in range(199))
    far = tuple([0] * 199 + [1])
    project = page(chart((*rows, far)))
    view = project.chart_view
    view.zoom_by(20)

    project.next_missing_button.click()

    assert QRectF(view.viewport().rect()).contains(view.cell_rect(199, 199))
