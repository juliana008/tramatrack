from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QPushButton

from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import (
    DEFAULT_SENSITIVITY,
    CellDoubt,
    ChartColors,
    HalfStitch,
    Sensitivity,
)
from tramatrack.domain.legend import LegendEntry
from tramatrack.ui.chart_preview import Thumbnail
from tramatrack.ui.color_preview import ColorGridPreview
from tramatrack.ui.color_step import (
    COL_COLOR,
    COL_LINE,
    COL_NAME,
    COL_POINTS,
    COL_SPLIT,
    COL_SYMBOL,
    ColorStep,
    plural,
)
from tramatrack.ui.zoom_view import PREFERRED_PX

WHITE = (255, 255, 255)
RED = (200, 30, 40)
CHART = ChartColors((WHITE, RED), ((0, 0, 1), (0, 0, 0)))
COLORS = ColorList.of(CHART)


def test_lists_each_color_with_its_points(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity(7))

    assert step.table.rowCount() == 2
    first_count = step.table.item(0, COL_POINTS)
    second_color = step.table.item(1, COL_COLOR)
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


def _tick(step: ColorStep, *rows: int) -> None:
    for row in rows:
        step._select_box(row).setChecked(True)


def _name_edit(step: ColorStep, row: int) -> QLineEdit:
    edit = step.table.cellWidget(row, COL_NAME)
    assert isinstance(edit, QLineEdit)
    return edit


def test_merge_waits_for_two_colors(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity())

    assert not step.merge_button.isEnabled()
    assert step.merge_button.text() == "Juntar cores"
    _tick(step, 0)
    assert not step.merge_button.isEnabled()
    _tick(step, 1)

    assert step.merge_button.isEnabled()
    assert step.merge_button.text() == "Juntar 2 cores"
    assert "“Cor 1”" in step.merge_hint.text()


def test_merge_button_asks_with_the_ticked_rows(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity())
    asked: list[list[int]] = []
    step.merge_requested.connect(asked.append)
    _tick(step, 0, 1)

    step.merge_button.click()

    assert asked == [[0, 1]]


def test_only_merged_colors_have_a_split_button(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS.merge([0, 1]), Sensitivity())
    asked: list[int] = []
    step.split_requested.connect(asked.append)

    holder = step.table.cellWidget(0, COL_SPLIT)
    assert holder is not None
    button = holder.findChild(QPushButton)
    assert button is not None
    button.click()

    assert asked == [0]
    step.show_colors(COLORS, Sensitivity())
    assert step.table.cellWidget(0, COL_SPLIT) is None


def test_typing_a_name_asks_to_rename(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity())
    asked: list[tuple[int, str]] = []
    step.rename_requested.connect(lambda row, name: asked.append((row, name)))

    edit = _name_edit(step, 1)
    edit.setText("  Vermelho ")
    edit.editingFinished.emit()

    assert asked == [(1, "Vermelho")]


def test_a_blank_name_goes_back_to_the_old_one(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity())
    asked: list[tuple[int, str]] = []
    step.rename_requested.connect(lambda row, name: asked.append((row, name)))

    edit = _name_edit(step, 0)
    edit.setText("   ")
    edit.editingFinished.emit()

    assert asked == []
    assert edit.text() == "Cor 1"


def test_undo_on_the_notice_is_forwarded(qapp: QApplication) -> None:
    step = ColorStep()
    asked: list[bool] = []
    step.undo_requested.connect(lambda: asked.append(True))

    step.show_notice("Pronto.")
    step.toast.undo_button.click()

    assert asked == [True]


def test_marking_fabric_asks_and_updates_the_summary(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity(5))
    asked: list[tuple[int, bool]] = []
    step.fabric_requested.connect(lambda row, on: asked.append((row, on)))

    step._fabric_box(0).setChecked(True)

    assert asked == [(0, True)]
    step.keep_colors(COLORS.set_fabric(0, True))
    assert step.summary.text() == "1 cor · 1 ponto a bordar"
    assert not step._select_box(0).isEnabled()
    assert step._select_box(1).isEnabled()


DOUBTED = ColorList.of(
    ChartColors((WHITE, RED), ((0, 0, 1), (0, 0, 0)), (CellDoubt(0, 2, 0),))
)


def test_no_notice_when_the_app_is_sure_of_every_cell(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity())

    assert step.doubt_notice.isHidden()


def test_notice_counts_the_cells_in_doubt_and_asks_to_check_them(
    qapp: QApplication,
) -> None:
    step = ColorStep()
    asked: list[bool] = []
    step.review_requested.connect(lambda: asked.append(True))

    step.show_colors(DOUBTED, Sensitivity())
    step.review_button.click()

    assert not step.doubt_notice.isHidden()
    assert step.doubt_text.text() == "O app teve pouca certeza em 1 ponto."
    assert asked == [True]


def test_notice_tells_when_every_cell_was_checked(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(DOUBTED.choose(0, 2, 0), Sensitivity())

    assert "conferiu todos os pontos" in step.doubt_text.text()
    assert step.table.item(0, COL_POINTS).text() == "6 pontos"  # type: ignore[union-attr]


def test_clearing_hides_the_notice(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(DOUBTED, Sensitivity())

    step.clear()

    assert step.doubt_notice.isHidden()


def test_symbol_column_shows_the_symbol_of_each_color() -> None:
    colors = ColorList.of(ChartColors(((250, 250, 250), (200, 30, 40)), ((0, 1),)))
    step = ColorStep()

    step.show_colors(colors, Sensitivity())

    assert step.table.horizontalHeaderItem(COL_SYMBOL).text() == "SÍMBOLO"  # type: ignore[union-attr]
    shown = [step.table.item(row, COL_SYMBOL).text() for row in range(2)]  # type: ignore[union-attr]
    assert shown == [group.symbol for group in colors.groups]
    assert len(set(shown)) == 2


def test_clicking_a_symbol_opens_the_panel_and_picking_asks_for_it(
    qapp: QApplication,
) -> None:
    colors = ColorList.of(ChartColors(((250, 250, 250), (200, 30, 40)), ((0, 1),)))
    step = ColorStep()
    step.show_colors(colors, Sensitivity())
    asked = []
    step.symbol_requested.connect(lambda row, symbol: asked.append((row, symbol)))

    picker = step.open_symbol_picker(1)

    assert picker is not None
    taken = colors.groups[0].symbol
    assert not picker.buttons[taken].isEnabled()
    assert picker.buttons[colors.groups[1].symbol].isChecked()
    picker.buttons["☂"].click()
    assert asked == [(1, "☂")]


def test_keep_colors_shows_the_new_symbol() -> None:
    colors = ColorList.of(ChartColors(((250, 250, 250), (200, 30, 40)), ((0, 1),)))
    step = ColorStep()
    step.show_colors(colors, Sensitivity())

    step.keep_colors(colors.set_symbol(0, "☂"))

    assert step.table.item(0, COL_SYMBOL).text() == "☂"  # type: ignore[union-attr]


def test_exact_colors_show_a_note_instead_of_the_slider(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity(), exact=True)

    assert step.sensitivity_controls.isHidden()
    assert not step.exact_note.isHidden()
    assert step.exact_note.text() == "Cores lidas direto do arquivo"
    assert step.merge_button.isEnabled() is False
    assert not step.merge_button.isHidden()


def test_colors_read_from_pixels_bring_the_slider_back(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity(), exact=True)

    step.show_colors(COLORS, Sensitivity())

    assert not step.sensitivity_controls.isHidden()
    assert step.exact_note.isHidden()


def test_clearing_brings_the_slider_back(qapp: QApplication) -> None:
    step = ColorStep()
    step.show_colors(COLORS, Sensitivity(), exact=True)

    step.clear()

    assert not step.sensitivity_controls.isHidden()
    assert step.exact_note.isHidden()


def test_shows_the_line_read_from_the_legend_or_a_dash(qapp: QApplication) -> None:
    step = ColorStep()
    colors = ColorList.of(CHART, (LegendEntry(RED, "Anchor", "00046"),), 5.0)

    step.show_colors(colors, Sensitivity(5))

    first, second = step.table.item(0, COL_LINE), step.table.item(1, COL_LINE)
    assert first is not None and second is not None
    assert first.text() == "—"
    assert second.text() == "Anchor 00046"


def _gap_colors() -> ColorList:
    chart = ChartColors((WHITE, RED), (tuple([0] * 100 + [1] * 100),))
    return ColorList.of(chart, (LegendEntry(RED, "Anchor", "00046", 140),), 5.0)


def test_warns_when_the_count_differs_from_the_legend(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(_gap_colors(), Sensitivity(5))

    assert not step.legend_notice.isHidden()
    assert "Anchor 00046: a legenda diz 140 pontos e o app achou 100." in (
        step.legend_text.text()
    )


def test_no_legend_warning_when_counts_agree_or_are_missing(
    qapp: QApplication,
) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity(5))

    assert step.legend_notice.isHidden()


def test_entendi_hides_the_legend_warning_until_it_changes(
    qapp: QApplication,
) -> None:
    step = ColorStep()
    colors = _gap_colors()
    step.show_colors(colors, Sensitivity(5))

    step.legend_ok_button.click()
    step.show_colors(colors, Sensitivity(5))

    assert step.legend_notice.isHidden()
    step.clear()
    step.show_colors(colors, Sensitivity(5))
    assert not step.legend_notice.isHidden()


def test_half_stitches_show_apart_from_the_points(qapp: QApplication) -> None:
    found = ChartColors(
        ((255, 255, 255), (250, 0, 0)),
        ((0, 0), (0, 0)),
        halves=(HalfStitch(0, 0, 1),) * 6,
    )
    step = ColorStep()

    step.show_colors(ColorList.of(found), Sensitivity(), exact=True)

    assert step.table.item(0, COL_POINTS).text() == "4 pontos"  # type: ignore[union-attr]
    assert step.table.item(1, COL_POINTS).text() == "0 pontos · 6 meios pontos"  # type: ignore[union-attr]
    assert step.summary.text() == "2 cores · 4 pontos · 6 meios pontos"


def _similar_colors() -> ColorList:
    chart = ChartColors((WHITE, (250, 250, 250), RED), ((0, 1, 2, 2),))
    return ColorList.of(chart)


def test_suggests_merging_two_similar_colors(qapp: QApplication) -> None:
    step = ColorStep()
    asked: list[list[int]] = []
    step.merge_requested.connect(asked.append)

    step.show_colors(_similar_colors(), Sensitivity(5))

    assert not step.similar_notice.isHidden()
    assert step.similar_text.text() == (
        "“Cor 1” e “Cor 2” são muito parecidas. Talvez sejam a mesma linha."
    )
    step.similar_merge_button.click()
    assert asked == [[0, 1]]


def test_no_suggestion_for_different_colors(qapp: QApplication) -> None:
    step = ColorStep()

    step.show_colors(COLORS, Sensitivity(5))

    assert step.similar_notice.isHidden()


def test_keeping_the_pair_apart_hides_the_suggestion(qapp: QApplication) -> None:
    step = ColorStep()
    colors = _similar_colors()
    step.show_colors(colors, Sensitivity(5))

    step.similar_keep_button.click()
    step.show_colors(colors, Sensitivity(5))

    assert step.similar_notice.isHidden()
    step.clear()
    step.show_colors(colors, Sensitivity(5))
    assert not step.similar_notice.isHidden()


def test_the_preview_asks_for_little_room_however_tall_the_chart(
    qapp: QApplication,
) -> None:
    preview = ColorGridPreview()
    preview.show_colors(ChartColors(((0, 0, 0),), ((0,),) * 200))

    assert preview.sizeHint().height() == PREFERRED_PX


def test_a_thumbnail_never_asks_for_the_height_of_a_wider_one(
    qapp: QApplication,
) -> None:
    thumbnail = Thumbnail()
    thumbnail.setMaximumWidth(400)

    assert thumbnail.heightForWidth(1800) == thumbnail.heightForWidth(400)


def test_the_buttons_move_the_sensitivity_one_level_at_a_time(
    qapp: QApplication,
) -> None:
    step = ColorStep()
    asked: list[int] = []
    step.sensitivity_changed.connect(asked.append)

    step.more_button.click()
    step.fewer_button.click()
    assert asked == [DEFAULT_SENSITIVITY + 1, DEFAULT_SENSITIVITY]

    step.slider.setValue(step.slider.minimum())
    assert not step.fewer_button.isEnabled()
    assert step.more_button.isEnabled()
