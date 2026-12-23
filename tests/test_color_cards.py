from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.domain.grid import Grid
from tramatrack.domain.progress import StitchCount, StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.ui.color_cards import card_title, count_text
from tramatrack.ui.screens import ProjectPage

CHART = StitchChart(
    Grid(3, 2, (0, 0), (3, 0), (3, 2), (0, 2)),
    (
        ChartColor("Tecido", (240, 240, 240), "", fabric=True),
        ChartColor("Vermelho", (179, 38, 46), "♥", "Anchor", "00398"),
        ChartColor("Azul", (30, 60, 160), "★"),
    ),
    ((0, 1, 1), (2, 2, 1)),
)


def test_counts_per_color_follow_marking_and_unmarking() -> None:
    progress = StitchProgress(CHART, [(0, 1)])
    assert progress.count_of_color(1) == StitchCount(1, 3)
    assert progress.count_of_color(2) == StitchCount(0, 2)
    assert progress.count_of_color(0) == StitchCount(0, 0)

    progress.set_done(1, 0, True)
    progress.set_done(0, 1, False)
    progress.set_done(0, 0, True)  # fabric: ignored

    assert progress.count_of_color(1) == StitchCount(0, 3)
    assert progress.count_of_color(2) == StitchCount(1, 2)
    assert progress.count_all() == StitchCount(1, 5)


def test_missing_and_percent_round_down() -> None:
    count = StitchCount(2, 3)
    assert count.missing == 1
    assert count.percent == 66
    assert StitchCount(0, 0).percent == 0
    assert StitchCount(3, 3).percent == 100


def test_card_text() -> None:
    assert card_title(CHART.colors[1]) == "Anchor 00398"
    assert card_title(CHART.colors[2]) == "Azul"
    assert count_text(StitchCount(2, 5)) == "2 de 5"


def test_side_panel_shows_a_card_per_color_and_updates_on_marking(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.show_chart(CHART)
    cards = page.color_cards

    assert list(cards.cards) == [1, 2]
    assert cards.cards[1].title_label.text() == "Anchor 00398"
    assert cards.cards[1].count_label.text() == "0 de 3"
    assert cards.project_count.text() == "0 de 5 · 0%"
    assert page.percent_label.text() == "0% concluído"

    progress = page.chart_view.progress
    assert progress is not None
    progress.set_done(0, 1, True)
    progress.set_done(0, 2, True)
    page.chart_view.marked.emit()

    assert cards.cards[1].count_label.text() == "2 de 3"
    assert cards.cards[1].percent_label.text() == "66%"
    assert cards.cards[1].bar.value() == 66
    assert cards.project_count.text() == "2 de 5 · 40%"
    assert cards.project_bar.value() == 40
    assert page.percent_label.text() == "40% concluído"


def test_side_panel_is_empty_without_a_chart(qapp: QApplication) -> None:
    page = ProjectPage()
    page.show_chart(CHART)
    page.show_chart(None)
    assert page.color_cards.cards == {}
    assert page.color_cards.project_count.text() == ""


def test_click_on_a_card_activates_its_color_and_again_clears_it(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.show_chart(CHART)
    cards = page.color_cards
    seen: list[int | None] = []
    cards.active_changed.connect(seen.append)
    assert cards.active is None
    assert cards.all_button.isChecked()

    cards.cards[2].click()
    assert cards.active == 2
    assert cards.cards[2].isChecked()
    assert not cards.cards[1].isChecked()
    assert not cards.all_button.isChecked()

    cards.cards[1].click()
    assert cards.active == 1
    assert not cards.cards[2].isChecked()

    cards.cards[1].click()
    assert cards.active is None
    assert not cards.cards[1].isChecked()
    assert cards.all_button.isChecked()
    assert seen == [2, 1, None]


def test_all_colors_button_and_escape_clear_the_active_color(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.show_chart(CHART)
    cards = page.color_cards
    cards.cards[1].click()
    cards.all_button.click()
    assert cards.active is None
    assert cards.all_button.isChecked()

    cards.cards[2].click()
    QTest.keyClick(page, Qt.Key.Key_Escape)
    assert cards.active is None
    assert not cards.cards[2].isChecked()


def test_a_new_chart_starts_with_no_active_color(qapp: QApplication) -> None:
    page = ProjectPage()
    page.show_chart(CHART)
    page.color_cards.cards[1].click()
    page.show_chart(CHART)
    assert page.color_cards.active is None


def test_choosing_a_card_fades_the_other_colors_in_the_chart(
    qapp: QApplication,
) -> None:
    page = ProjectPage()
    page.show_chart(CHART)

    page.color_cards.cards[2].click()
    assert page.chart_view.active_color == 2

    QTest.keyClick(page, Qt.Key.Key_Escape)
    assert page.chart_view.active_color is None

    page.color_cards.cards[1].click()
    page.show_chart(CHART)
    assert page.chart_view.active_color is None


def test_footer_percent_is_empty_without_a_chart(qapp: QApplication) -> None:
    page = ProjectPage()
    page.show_chart(None)
    assert page.percent_label.text() == ""
