import pytest

from tramatrack.domain.colors import (
    DEFAULT_SENSITIVITY,
    MAX_SENSITIVITY,
    MAX_TOLERANCE,
    MIN_SENSITIVITY,
    MIN_TOLERANCE,
    CellDoubt,
    ChartColors,
    InvalidColorsError,
    InvalidSensitivityError,
    Sensitivity,
)

RED = (200, 30, 40)
WHITE = (255, 255, 255)
GREEN = (40, 120, 60)


def test_default_sensitivity_is_the_middle_level() -> None:
    assert Sensitivity().level == DEFAULT_SENSITIVITY
    assert MIN_SENSITIVITY < DEFAULT_SENSITIVITY < MAX_SENSITIVITY


@pytest.mark.parametrize("level", [MIN_SENSITIVITY - 1, MAX_SENSITIVITY + 1])
def test_sensitivity_out_of_range_is_refused(level: int) -> None:
    with pytest.raises(InvalidSensitivityError):
        Sensitivity(level)


def test_tolerance_goes_from_loose_to_strict() -> None:
    assert Sensitivity(MIN_SENSITIVITY).tolerance == pytest.approx(MAX_TOLERANCE)
    assert Sensitivity(MAX_SENSITIVITY).tolerance == pytest.approx(MIN_TOLERANCE)


def test_each_level_shrinks_the_tolerance_by_the_same_factor() -> None:
    levels = range(MIN_SENSITIVITY, MAX_SENSITIVITY + 1)
    tolerances = [Sensitivity(level).tolerance for level in levels]
    ratios = [
        after / before
        for before, after in zip(tolerances, tolerances[1:], strict=False)
    ]

    assert all(ratio < 1 for ratio in ratios)
    assert ratios == pytest.approx([ratios[0]] * len(ratios))


def test_size_counts_and_color_of_a_cell() -> None:
    colors = ChartColors((RED, WHITE), ((0, 1, 1), (1, 1, 0)))

    assert (colors.rows, colors.cols) == (2, 3)
    assert colors.counts == (2, 4)
    assert colors.color_of(0, 0) == RED
    assert colors.color_of(1, 2) == RED
    assert colors.color_of(1, 0) == WHITE


def test_by_use_puts_the_most_used_color_first() -> None:
    colors = ChartColors((RED, WHITE, GREEN), ((0, 1, 1), (1, 2, 2), (1, 1, 2)))

    ordered = colors.by_use()

    assert ordered.palette == (WHITE, GREEN, RED)
    assert ordered.counts == (5, 3, 1)
    for row in range(3):
        for col in range(3):
            assert ordered.color_of(row, col) == colors.color_of(row, col)


def test_by_use_keeps_ties_in_order_and_drops_unused_colors() -> None:
    colors = ChartColors((RED, GREEN, WHITE), ((0, 2), (2, 0)))

    assert colors.by_use().palette == (RED, WHITE)


def test_by_use_keeps_the_doubts_on_the_same_colors() -> None:
    colors = ChartColors(
        (RED, WHITE, GREEN),
        ((0, 1, 1), (1, 2, 2), (1, 1, 2)),
        doubts=(CellDoubt(0, 0, 2), CellDoubt(1, 1, 1)),
    )

    ordered = colors.by_use()

    assert ordered.doubts == (CellDoubt(0, 0, 1), CellDoubt(1, 1, 0))
    for doubt, before in zip(ordered.doubts, colors.doubts, strict=True):
        assert ordered.palette[doubt.other] == colors.palette[before.other]


def test_by_use_drops_a_doubt_about_an_unused_color() -> None:
    colors = ChartColors((RED, GREEN, WHITE), ((0, 2), (2, 0)), (CellDoubt(0, 0, 1),))

    assert colors.by_use().doubts == ()


@pytest.mark.parametrize(
    "doubt",
    [CellDoubt(2, 0, 1), CellDoubt(0, 2, 1), CellDoubt(0, 0, 2), CellDoubt(0, 0, 0)],
    ids=["row outside", "col outside", "past palette", "own color"],
)
def test_doubts_that_do_not_fit_are_refused(doubt: CellDoubt) -> None:
    with pytest.raises(InvalidColorsError):
        ChartColors((RED, WHITE), ((0, 1), (1, 0)), (doubt,))


@pytest.mark.parametrize(
    ("palette", "cells"),
    [
        ((RED,), ()),
        ((RED,), ((),)),
        ((RED,), ((0, 0), (0,))),
        ((RED,), ((0, 1),)),
        ((RED,), ((-1,),)),
        (((256, 0, 0),), ((0,),)),
    ],
    ids=["no rows", "empty row", "ragged", "past palette", "negative", "not rgb"],
)
def test_colors_that_do_not_fit_the_cells_are_refused(
    palette: tuple[tuple[int, int, int], ...], cells: tuple[tuple[int, ...], ...]
) -> None:
    with pytest.raises(InvalidColorsError):
        ChartColors(palette, cells)
