from PySide6.QtWidgets import QApplication, QCheckBox

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import ChartColors, Sensitivity
from tramatrack.ui.color_preview import color_grid_image
from tramatrack.ui.color_step import COL_COLOR, COL_SELECT, ColorStep

COLORS = ChartColors(((200, 0, 0), (0, 0, 200)), ((0, 1),))
MIDDLE = 6
"""A pixel in the middle of a preview cell."""


def pixel(highlighted: frozenset[int], cell: int) -> tuple[int, ...]:
    image = color_grid_image(COLORS, highlighted)
    return tuple(int(v) for v in image[MIDDLE, cell * 12 + MIDDLE])


def test_the_other_colors_fade() -> None:
    assert pixel(frozenset({0}), 0) == (200, 0, 0)
    assert min(pixel(frozenset({0}), 1)) > 190


def test_the_background_is_dark_behind_a_light_color() -> None:
    colors = ChartColors(((250, 250, 250), (0, 0, 200)), ((0, 1),))

    image = color_grid_image(colors, frozenset({0}))

    assert max(int(v) for v in image[MIDDLE, 12 + MIDDLE]) < 120


def test_clicking_a_color_highlights_it_until_clicked_again(
    qapp: QApplication,
) -> None:
    step = ColorStep()
    step.show_colors(ColorList.of(COLORS), Sensitivity(3))

    step.table.cellClicked.emit(1, COL_COLOR)
    assert step.preview.highlighted == {1}

    step.table.cellClicked.emit(1, COL_COLOR)
    assert step.preview.highlighted == frozenset()


def test_ticked_colors_are_highlighted(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(ColorList.of(COLORS), Sensitivity(3))
    holder = step.table.cellWidget(0, COL_SELECT)
    assert holder is not None
    box = holder.findChild(QCheckBox)
    assert box is not None

    box.setChecked(True)

    assert step.preview.highlighted == {0}


def test_all_colors_can_be_shown_again(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(ColorList.of(COLORS), Sensitivity(3))
    assert not step.all_colors_button.isEnabled()
    holder = step.table.cellWidget(0, COL_SELECT)
    assert holder is not None
    box = holder.findChild(QCheckBox)
    assert box is not None
    box.setChecked(True)
    step.table.cellClicked.emit(1, COL_COLOR)

    step.all_colors_button.click()

    assert step.preview.highlighted == frozenset()
    assert not step.all_colors_button.isEnabled()
    assert box.isChecked()

    step.table.cellClicked.emit(1, COL_COLOR)
    assert step.preview.highlighted == {0, 1}
