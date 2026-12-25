import pytest

from tramatrack.domain.color_list import ColorList, DoubtfulCell, InvalidMergeError
from tramatrack.domain.colors import CellDoubt, ChartColors, HalfStitch
from tramatrack.domain.legend import LegendEntry
from tramatrack.domain.threads import Thread

A, B, C = (250, 250, 250), (200, 30, 40), (30, 120, 60)
FOUND = ChartColors((A, B, C), ((0, 1, 2), (2, 2, 0)))


def test_starts_with_a_named_group_per_color() -> None:
    colors = ColorList.of(FOUND)

    assert [group.name for group in colors.groups] == ["Cor 1", "Cor 2", "Cor 3"]
    assert [group.count for group in colors.groups] == [2, 1, 3]
    assert colors.chart_colors == FOUND


def test_rename_changes_only_that_name() -> None:
    colors = ColorList.of(FOUND).rename(1, " Vermelho ")

    assert [group.name for group in colors.groups] == ["Cor 1", "Vermelho", "Cor 3"]


def test_blank_rename_keeps_the_name() -> None:
    colors = ColorList.of(FOUND)

    assert colors.rename(0, "  ") is colors


def test_merge_sums_points_and_keeps_the_first_name_and_color() -> None:
    merged = ColorList.of(FOUND).merge([2, 0])

    assert [group.name for group in merged.groups] == ["Cor 1", "Cor 2"]
    assert merged.groups[0].count == 5
    assert merged.groups[0].rgb == A
    assert merged.groups[0].merged
    assert not merged.groups[1].merged


def test_merged_chart_colors_point_every_cell_to_the_joined_color() -> None:
    chart = ColorList.of(FOUND).merge([0, 2]).chart_colors

    assert chart.palette == (A, B)
    assert chart.cells == ((0, 1, 0), (0, 0, 0))


def test_merging_a_merged_color_again_keeps_every_original() -> None:
    twice = ColorList.of(FOUND).merge([0, 1]).merge([0, 1])

    assert len(twice.groups) == 1
    assert twice.groups[0].count == 6
    assert twice.groups[0].sources == (0, 1, 2)
    assert [part.name for part in twice.groups[0].parts] == ["Cor 1", "Cor 2", "Cor 3"]


def test_split_gives_back_the_original_colors() -> None:
    original = ColorList.of(FOUND)

    assert original.merge([0, 1]).split(0) == original


@pytest.mark.parametrize("indexes", [[], [1], [1, 1], [0, 3], [-1, 0]])
def test_merge_needs_two_colors_of_the_list(indexes: list[int]) -> None:
    with pytest.raises(InvalidMergeError):
        ColorList.of(FOUND).merge(indexes)


def test_only_a_merged_color_can_be_split() -> None:
    with pytest.raises(InvalidMergeError):
        ColorList.of(FOUND).split(0)


def test_fabric_color_is_left_out_of_the_stitch_count() -> None:
    colors = ColorList.of(FOUND).set_fabric(0, True)

    assert colors.groups[0].fabric
    assert colors.stitch_count == 4
    assert len(colors.stitch_groups) == 2
    assert not colors.set_fabric(0, False).groups[0].fabric


def test_a_fabric_color_cannot_be_merged() -> None:
    colors = ColorList.of(FOUND).set_fabric(0, True)

    with pytest.raises(InvalidMergeError):
        colors.merge([0, 1])


DOUBTED = ChartColors(
    (A, B, C), ((0, 1, 2), (2, 2, 0)), (CellDoubt(0, 1, 2), CellDoubt(1, 2, 1))
)


def test_doubtful_cells_name_the_colors_by_their_place_in_the_list() -> None:
    colors = ColorList.of(DOUBTED)

    assert colors.doubtful_cells == (
        DoubtfulCell(0, 1, group=1, other=2, chosen=1),
        DoubtfulCell(1, 2, group=0, other=1, chosen=0),
    )
    assert colors.chart_colors == DOUBTED


def test_merging_the_two_colors_of_a_doubt_settles_it() -> None:
    merged = ColorList.of(DOUBTED).merge([1, 2])

    assert merged.doubtful_cells == (DoubtfulCell(1, 2, group=0, other=1, chosen=0),)
    assert merged.chart_colors.doubts == (CellDoubt(1, 2, 1),)


def test_splitting_brings_the_doubt_back() -> None:
    split = ColorList.of(DOUBTED).merge([1, 2]).split(1)

    assert len(split.doubtful_cells) == 2


def test_choosing_another_color_changes_only_that_cell_and_the_counts() -> None:
    colors = ColorList.of(DOUBTED).choose(0, 1, 2)

    assert colors.chart_colors.cells == ((0, 2, 2), (2, 2, 0))
    assert [group.count for group in colors.groups] == [2, 0, 4]
    assert colors.doubtful_cells[0] == DoubtfulCell(
        0, 1, group=1, other=2, chosen=2, checked=True
    )
    assert colors.chart_colors.doubts == (CellDoubt(1, 2, 1),)


def test_confirming_the_suggestion_checks_the_cell_without_changes() -> None:
    colors = ColorList.of(DOUBTED).choose(1, 2, 0)

    assert colors.chart_colors.cells == FOUND.cells
    assert [group.count for group in colors.groups] == [2, 1, 3]
    assert colors.doubtful_cells[1].checked


def test_choosing_again_replaces_the_first_choice() -> None:
    colors = ColorList.of(DOUBTED).choose(0, 1, 2).choose(0, 1, 0)

    assert len(colors.choices) == 1
    assert colors.chart_colors.cells[0] == (0, 0, 2)
    assert [group.count for group in colors.groups] == [3, 0, 3]


def test_a_choice_stays_through_merge_and_split() -> None:
    chosen = ColorList.of(DOUBTED).choose(0, 0, 1)

    merged = chosen.merge([1, 2])
    assert merged.groups[1].count == 5
    split = merged.split(1)
    assert [group.count for group in split.groups] == [1, 2, 3]
    assert split.chart_colors.cells[0][0] == 1


def test_a_choice_of_a_merged_color_goes_to_its_first_part() -> None:
    merged = ColorList.of(DOUBTED).merge([2, 1])

    split = merged.choose(0, 0, 1).split(1)

    assert split.groups[1].count == 2
    assert split.chart_colors.color_of(0, 0) == B


@pytest.mark.parametrize(("row", "col", "index"), [(2, 0, 0), (0, 3, 0), (0, 0, 3)])
def test_choosing_outside_the_chart_or_the_list_is_refused(
    row: int, col: int, index: int
) -> None:
    with pytest.raises(IndexError):
        ColorList.of(DOUBTED).choose(row, col, index)


def test_every_color_gets_its_own_symbol() -> None:
    many = ChartColors(((0, 0, 0),) * 70, (tuple(range(70)),))
    symbols = [group.symbol for group in ColorList.of(many).groups]

    assert all(symbols)
    assert len(set(symbols)) == 70


def test_merge_keeps_the_first_symbol_and_split_gives_them_back() -> None:
    colors = ColorList.of(FOUND)
    first, third = colors.groups[0].symbol, colors.groups[2].symbol
    merged = colors.merge([2, 0])

    assert merged.groups[0].symbol == first
    assert merged.groups[1].symbol == colors.groups[1].symbol
    assert [group.symbol for group in merged.split(0).groups] == [
        first,
        third,
        colors.groups[1].symbol,
    ]


def test_symbols_stay_with_their_color_after_a_rename_or_fabric_mark() -> None:
    colors = ColorList.of(FOUND)
    edited = colors.rename(0, "Branco").set_fabric(0, True)

    assert [g.symbol for g in edited.groups] == [g.symbol for g in colors.groups]


def test_set_symbol_changes_only_that_color() -> None:
    colors = ColorList.of(FOUND)
    edited = colors.set_symbol(0, "☂")

    assert edited.groups[0].symbol == "☂"
    assert [g.symbol for g in edited.groups[1:]] == [
        g.symbol for g in colors.groups[1:]
    ]


def test_set_symbol_refuses_a_symbol_of_another_color_or_a_blank() -> None:
    colors = ColorList.of(FOUND)

    with pytest.raises(ValueError, match="another color"):
        colors.set_symbol(0, colors.groups[1].symbol)
    with pytest.raises(ValueError, match="needs a symbol"):
        colors.set_symbol(0, "  ")
    assert colors.set_symbol(0, colors.groups[0].symbol) is colors


def test_a_merged_color_keeps_its_new_symbol_and_split_gives_it_to_the_first() -> None:
    colors = ColorList.of(FOUND)
    merged = colors.merge([0, 2]).set_symbol(0, "☂")

    assert merged.groups[0].symbol == "☂"
    assert merged.split(0).groups[0].symbol == "☂"
    # The hidden part still owns its symbol, so no other color may take it.
    with pytest.raises(ValueError, match="another color"):
        merged.set_symbol(1, colors.groups[2].symbol)


def _legend_list(*entries: LegendEntry, tolerance: float = 5.0) -> ColorList:
    found = ChartColors(((255, 0, 0), (0, 0, 255)), ((0, 1),))
    return ColorList.of(found, entries, tolerance)


def test_a_legend_line_fills_the_brand_and_code_of_the_nearest_color() -> None:
    colors = _legend_list(LegendEntry((250, 2, 0), "DMC", "666"))

    assert (colors.groups[0].brand, colors.groups[0].code) == ("DMC", "666")
    assert (colors.groups[1].brand, colors.groups[1].code) == ("", "")
    assert colors.groups[0].name == "Cor 1"


def test_a_legend_line_far_from_every_color_is_ignored() -> None:
    colors = _legend_list(LegendEntry((0, 200, 0), "DMC", "700"))

    assert all(group.code == "" for group in colors.groups)


def test_a_color_repeated_in_the_legend_keeps_the_first_code() -> None:
    colors = _legend_list(
        LegendEntry((255, 0, 0), "DMC", "666"),
        LegendEntry((254, 0, 0), "Anchor", "46"),
    )

    assert (colors.groups[0].brand, colors.groups[0].code) == ("DMC", "666")


def test_a_merged_color_keeps_the_line_of_its_first_part() -> None:
    colors = _legend_list(LegendEntry((255, 0, 0), "DMC", "666")).merge([0, 1])

    assert colors.groups[0].code == "666"


def _counted_list(*stitches: int | None) -> ColorList:
    # 100 red cells and 100 blue cells
    found = ChartColors(((255, 0, 0), (0, 0, 255)), (tuple([0] * 100 + [1] * 100),))
    legend = (
        LegendEntry((255, 0, 0), "DMC", "666", stitches[0]),
        LegendEntry((0, 0, 255), "DMC", "796", stitches[1]),
    )
    return ColorList.of(found, legend, 5.0)


def test_a_count_far_from_the_legend_is_a_difference() -> None:
    gaps = _counted_list(140, 100).count_differences

    assert len(gaps) == 1
    assert (gaps[0].code, gaps[0].legend, gaps[0].found) == ("666", 140, 100)


def test_the_tolerance_is_the_larger_of_two_percent_and_three_stitches() -> None:
    assert _counted_list(103, 98).count_differences == ()
    assert len(_counted_list(104, 100).count_differences) == 1
    big = ChartColors(((255, 0, 0),), (tuple([0] * 1000),))
    entry = (LegendEntry((255, 0, 0), "DMC", "666", 1020),)
    assert ColorList.of(big, entry, 5.0).count_differences == ()
    entry = (LegendEntry((255, 0, 0), "DMC", "666", 1021),)
    assert len(ColorList.of(big, entry, 5.0).count_differences) == 1


def test_colors_without_a_legend_count_are_not_checked() -> None:
    assert _counted_list(None, None).count_differences == ()


def test_a_merged_color_is_checked_against_the_sum_of_its_parts() -> None:
    merged = _counted_list(100, 100).merge([0, 1])

    assert merged.count_differences == ()
    assert len(_counted_list(100, 50).merge([0, 1]).count_differences) == 1


def test_half_stitches_are_counted_apart_and_add_up_on_merge() -> None:
    found = ChartColors(
        ((255, 255, 255), (250, 0, 0), (0, 0, 250)),
        ((0, 0), (0, 0)),
        halves=(HalfStitch(0, 0, 1), HalfStitch(1, 1, 1), HalfStitch(0, 1, 2)),
    )

    colors = ColorList.of(found)

    assert [g.half_count for g in colors.groups] == [0, 2, 1]
    assert colors.half_stitch_count == 3
    assert colors.stitch_count == 4
    assert colors.merge([1, 2]).groups[1].half_count == 3
    assert len(colors.chart_colors.halves) == 3


def test_similar_pairs_lists_close_colors_most_alike_first() -> None:
    close, closer = (200, 200, 200), (198, 198, 198)
    found = ChartColors((A, close, (30, 120, 60), closer), ((0, 1, 2, 3),))

    pairs = ColorList.of(found).similar_pairs()

    assert [(pair.first, pair.second) for pair in pairs] == [(1, 3)]


def test_similar_pairs_ignores_fabric_and_distant_colors() -> None:
    found = ChartColors((A, (248, 248, 248), B), ((0, 1, 2),))
    colors = ColorList.of(found)

    assert len(colors.similar_pairs()) == 1
    assert colors.set_fabric(1, True).similar_pairs() == ()
    assert colors.similar_pairs(threshold=0.1) == ()


def test_accepting_all_doubts_checks_the_rest_and_keeps_the_choices() -> None:
    colors = ColorList.of(DOUBTED).choose(0, 1, 2).accept_doubts()

    assert all(cell.checked for cell in colors.doubtful_cells)
    assert colors.chart_colors.cells[0][1] == 2
    assert colors.chart_colors.doubts == ()
    assert colors.accept_doubts() is colors


def test_accepting_all_doubts_changes_no_cell() -> None:
    colors = ColorList.of(DOUBTED).accept_doubts()

    assert colors.chart_colors.cells == FOUND.cells
    assert [group.count for group in colors.groups] == [2, 1, 3]


def test_the_name_follows_the_thread_until_the_person_types_one() -> None:
    found = ChartColors(((250, 0, 0), (0, 0, 250)), ((0, 1),))
    red = Thread("Anchor", "1", (250, 0, 0), color_name="Vermelho inventado")
    blue = Thread("Anchor", "2", (0, 0, 250), color_name="Azul inventado")

    colors = ColorList.of(found).with_threads([red, blue])
    assert [g.name for g in colors.groups] == [red.color_name, blue.color_name]
    assert colors.set_thread(0, blue).groups[0].name == blue.color_name
    assert colors.set_thread(0, None).groups[0].name == "Cor 1"

    renamed = colors.rename(0, "Flor").set_thread(0, blue)
    assert renamed.groups[0].name == "Flor"
