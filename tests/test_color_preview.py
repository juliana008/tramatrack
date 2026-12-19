from PySide6.QtWidgets import QApplication

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.ui.color_preview import CELL_PX, color_grid_image
from tramatrack.ui.color_step import ColorStep

WHITE = (255, 255, 255)
RED = (200, 30, 40)
BLUE = (20, 40, 200)
CHART = ChartColors((WHITE, RED, BLUE), ((0, 1, 2), (2, 2, 1)))


def test_each_cell_has_its_color_inside_the_lines() -> None:
    image = color_grid_image(CHART)

    assert image.shape == (2 * CELL_PX + 1, 3 * CELL_PX + 1, 3)
    middle = CELL_PX // 2
    assert tuple(image[middle, middle]) == WHITE
    assert tuple(image[middle, CELL_PX + middle]) == RED
    assert tuple(image[CELL_PX + middle, middle]) == BLUE
    assert int(image[0, middle].max()) < 255
    assert int(image[middle, CELL_PX].max()) < 255


def test_the_cores_step_shows_the_chart_with_the_colors(qapp: QApplication) -> None:
    step = ColorStep()
    colors = ColorList.of(CHART)

    step.show_colors(colors, Sensitivity(7))
    assert step.preview.size_shown == (3, 2)

    merged = colors.merge([1, 2])
    step.show_colors(merged, Sensitivity(7))
    item_image = step.preview._item.pixmap().toImage()
    red_cell = item_image.pixelColor(CELL_PX + CELL_PX // 2, CELL_PX // 2)
    blue_cell = item_image.pixelColor(CELL_PX // 2, CELL_PX + CELL_PX // 2)
    assert red_cell == blue_cell

    step.clear()
    assert step.preview.size_shown == (0, 0)
