from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.domain.colors import DEFAULT_SENSITIVITY, ChartColors, Sensitivity
from tramatrack.ui.color_step import ColorStep, plural

WHITE = (255, 255, 255)
RED = (200, 30, 40)
COLORS = ChartColors((WHITE, RED), ((0, 0, 1), (0, 0, 0)))


def test_lists_each_color_with_its_points(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity(7))

    assert step.table.rowCount() == 2
    first_count = step.table.item(0, 1)
    second_color = step.table.item(1, 0)
    assert first_count is not None and second_color is not None
    assert first_count.text() == "5 pontos"
    assert second_color.toolTip() == "#C81E28"
    assert step.summary.text() == "2 cores · 6 pontos"
    assert step.sensitivity == 7


def test_summary_agrees_with_one() -> None:
    assert plural(1, "cor", "cores") == "1 cor"
    assert plural(0, "ponto", "pontos") == "0 pontos"


def test_showing_colors_does_not_ask_to_regroup(qapp: QApplication) -> None:
    step = ColorStep()
    asked: list[int] = []
    step.sensitivity_changed.connect(asked.append)

    step.show_colors(COLORS, Sensitivity(3))

    assert asked == []


def test_slider_starts_in_the_middle_and_goes_from_fewer_to_more(
    qapp: QApplication,
) -> None:
    step = ColorStep()

    assert step.sensitivity == DEFAULT_SENSITIVITY
    assert (step.slider.minimum(), step.slider.maximum()) == (1, 10)


def test_keys_ask_to_regroup_at_once(qapp: QApplication) -> None:
    step = ColorStep()
    asked: list[int] = []
    step.sensitivity_changed.connect(asked.append)

    QTest.keyClick(step.slider, Qt.Key.Key_Right)

    assert asked == [DEFAULT_SENSITIVITY + 1]


def test_dragging_waits_for_the_release(qapp: QApplication) -> None:
    step = ColorStep()
    asked: list[int] = []
    step.sensitivity_changed.connect(asked.append)

    step.slider.setSliderDown(True)
    step.slider.setValue(8)
    step.slider.setValue(9)
    assert asked == []
    step.slider.setSliderDown(False)

    assert asked == [9]


def test_clear_goes_back_to_the_start(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity(9))

    step.clear()

    assert step.table.rowCount() == 0
    assert step.summary.text() == ""
    assert step.sensitivity == DEFAULT_SENSITIVITY
