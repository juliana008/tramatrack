import pytest

from tramatrack.domain.color_list import ColorList, DoubtfulCell, InvalidMergeError
from tramatrack.domain.colors import CellDoubt, ChartColors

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
        DoubtfulCell(0, 1, group=1, other=2),
        DoubtfulCell(1, 2, group=0, other=1),
    )
    assert colors.chart_colors == DOUBTED


def test_merging_the_two_colors_of_a_doubt_settles_it() -> None:
    merged = ColorList.of(DOUBTED).merge([1, 2])

    assert merged.doubtful_cells == (DoubtfulCell(1, 2, group=0, other=1),)
    assert merged.chart_colors.doubts == (CellDoubt(1, 2, 1),)


def test_splitting_brings_the_doubt_back() -> None:
    split = ColorList.of(DOUBTED).merge([1, 2]).split(1)

    assert len(split.doubtful_cells) == 2
