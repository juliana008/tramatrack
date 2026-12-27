"""The choices of the person through changes of sensitivity (issue #180)."""

import pytest

from tramatrack.domain.color_carry import carry_choices
from tramatrack.domain.color_list import ColorList
from tramatrack.domain.colors import CellDoubt, ChartColors, Rgb
from tramatrack.domain.threads import Thread

RED, WINE, PINK, BLUE = (200, 0, 0), (190, 10, 10), (230, 90, 90), (0, 0, 200)
TONES = "RRRRRRRRWWWWPPBBBBBB"
"""Tone of each cell of the chart: 8 red, 4 wine, 2 pink and 6 blue."""
THREADS = [
    Thread("Anchor", "1", RED, color_name="Vermelho do catálogo"),
    Thread("Anchor", "2", BLUE, color_name="Azul do catálogo"),
    Thread("Anchor", "46", (1, 2, 3)),
    Thread("Anchor", "47", (4, 5, 6)),
    Thread("Anchor", "99", (7, 8, 9)),
]
T46, T47, T99 = THREADS[2:]
RGB: dict[str, Rgb] = {"R": RED, "W": WINE, "P": PINK, "B": BLUE}


def _group(*tones: str, doubts: tuple[CellDoubt, ...] = ()) -> ColorList:
    """A grouping that sees the tones of each argument as one color."""
    cells = tuple(
        next(index for index, group in enumerate(tones) if tone in group)
        for tone in TONES
    )
    found = ChartColors(tuple(RGB[group[0]] for group in tones), (cells,), doubts)
    return ColorList.of(found).with_threads(THREADS)


def _fine() -> ColorList:
    return _group("R", "B", "W", "P")


def _coarse() -> ColorList:
    return _group("RW", "B", "P")


def test_every_kind_of_choice_goes_to_the_same_color_in_another_place() -> None:
    before = _fine().set_thread(1, T46).rename(1, "Céu").set_symbol(1, "☂")
    before = before.set_fabric(3, True).set_thread(0, None)

    after = carry_choices(before, _group("B", "P", "R", "W"))

    sky, paper, red, wine = after.groups
    assert (sky.name, sky.code, sky.symbol, sky.suggested) == ("Céu", "46", "☂", False)
    assert paper.fabric and not sky.fabric
    assert (red.code, red.suggested) == ("", False)
    assert wine.suggested


def test_a_join_shows_the_larger_color_and_coming_back_restores_both() -> None:
    before = _fine().set_thread(0, T46).rename(0, "Vermelho")
    before = before.set_thread(2, T47).rename(2, "Vinho").set_symbol(2, "☂")

    joined = carry_choices(before, _coarse())
    assert (joined.groups[0].name, joined.groups[0].code) == ("Vermelho", "46")
    assert len(joined.groups) == 3

    # Several steps away and back lose nothing.
    far = carry_choices(joined, _group("RWPB"))
    assert far.groups[0].name == "Vermelho"
    assert carry_choices(far, _fine()).groups == before.groups


def test_only_the_smaller_color_was_chosen_so_its_choice_is_kept() -> None:
    joined = carry_choices(_fine().set_thread(2, T47), _coarse())

    assert joined.groups[0].code == "47"


def test_a_split_leaves_the_choices_with_the_larger_tone() -> None:
    before = _coarse().set_thread(0, T46).rename(0, "Vermelho")

    red, _, wine, _ = carry_choices(before, _fine()).groups

    assert (red.name, red.code) == ("Vermelho", "46")
    assert (wine.code, wine.suggested, wine.renamed) == ("1", True, False)


def test_an_edit_replaces_the_choice_it_changed_with_every_sensitivity() -> None:
    before = _fine().set_thread(0, T46).set_thread(2, T47)
    joined = carry_choices(before, _coarse()).set_thread(0, T99)

    back = carry_choices(joined, _fine())
    assert [back.groups[0].code, back.groups[2].code] == ["99", "47"]

    again = carry_choices(back.set_thread(0, T46), _coarse())
    assert again.groups[0].code == "46"


def test_an_edit_of_a_join_leaves_the_smaller_hidden_choice_alone() -> None:
    joined = carry_choices(_fine().set_thread(2, T47), _coarse()).set_thread(0, T99)

    back = carry_choices(joined, _fine())

    assert [back.groups[0].code, back.groups[2].code] == ["99", "47"]
    assert carry_choices(back, _coarse()).groups[0].code == "99"


def test_a_fabric_mark_taken_off_does_not_come_back() -> None:
    before = _fine().set_fabric(0, True)
    after = carry_choices(before, _coarse())
    assert after.groups[0].fabric

    back = carry_choices(after.set_fabric(0, False), _fine())

    assert not any(group.fabric for group in back.groups)


def test_colors_joined_by_the_person_stay_joined() -> None:
    before = _fine().merge([1, 3]).rename(1, "Flor").set_thread(1, T46)

    # The order of the colors changed, and the first part still leads.
    after = carry_choices(before, _group("P", "RW", "B"))
    flower = after.groups[0]
    assert (flower.name, flower.code, flower.rgb) == ("Flor", "46", BLUE)
    assert (flower.count, len(after.groups)) == (8, 2)

    # Both parts are one color here, and two again on the way back.
    one = carry_choices(after, _group("PB", "RW"))
    assert (one.groups[0].name, one.groups[0].merged) == ("Flor", False)
    assert carry_choices(one, _fine()).groups == before.groups


def test_a_join_edited_while_it_is_one_color_keeps_the_edit() -> None:
    before = _fine().merge([1, 3]).set_thread(1, T46)
    one = carry_choices(before, _group("R", "PB", "W")).set_thread(1, T99)

    back = carry_choices(one, _fine())

    assert (back.groups[1].code, back.groups[1].merged) == ("99", True)


def test_a_join_undone_with_another_sensitivity_stays_undone() -> None:
    moved = carry_choices(_fine().merge([1, 3]), _coarse())
    assert moved.groups[1].merged

    back = carry_choices(moved.split(1), _fine())

    assert not any(group.merged for group in back.groups)


def test_a_join_inside_a_larger_one_stays() -> None:
    moved = carry_choices(_fine().merge([1, 3]), _coarse()).merge([0, 1])

    back = carry_choices(moved, _fine())

    assert [group.sources for group in back.groups] == [(0, 1, 3), (2,)]


def test_a_fabric_color_is_not_pulled_into_a_join() -> None:
    before = _fine().merge([1, 3]).set_fabric(0, True)

    after = carry_choices(before, _group("RP", "B", "W"))

    assert not any(group.merged for group in after.groups)
    assert after.groups[0].fabric


def test_symbols_stay_different() -> None:
    first = _fine()
    before = first.set_symbol(3, "☂").set_symbol(2, first.groups[3].symbol)

    after = carry_choices(before, _group("P", "W", "R", "B"))

    symbols = [group.symbol for group in after.groups]
    assert symbols[:2] == ["☂", first.groups[3].symbol]
    assert len(set(symbols)) == 4


def test_the_same_symbol_chosen_apart_goes_to_the_latest_choice() -> None:
    hidden = carry_choices(_fine().set_symbol(0, "☂").set_symbol(2, "☎"), _coarse())
    back = carry_choices(hidden.set_symbol(1, "☎"), _fine())

    assert back.groups[1].symbol == "☎"
    assert len({group.symbol for group in back.groups}) == 4


def test_checked_cells_stay_checked_and_only_new_doubts_are_pending() -> None:
    doubted = _group("R", "B", "W", "P", doubts=(CellDoubt(0, 0, 2),))
    before = doubted.choose(0, 0, 2)

    coarse = _group("RW", "B", "P", doubts=(CellDoubt(0, 12, 0),))
    after = carry_choices(before, coarse)
    assert [(c.col, c.checked) for c in after.doubtful_cells] == [
        (0, True),
        (12, False),
    ]

    # A checked cell can still be changed, although nothing doubts it now.
    changed = after.choose(0, 0, 1)
    assert changed.doubtful_cells[0].chosen == 1
    assert changed.groups[1].count == 7

    # The color chosen comes back even after being part of another one.
    back = carry_choices(after, doubted)
    assert back.doubtful_cells == before.doubtful_cells
    assert back.groups == before.groups


def test_a_chart_of_another_size_is_refused() -> None:
    with pytest.raises(ValueError, match="another size"):
        carry_choices(_fine(), ColorList.of(ChartColors((RED,), ((0,),))))
