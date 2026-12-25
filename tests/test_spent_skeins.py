"""Skeins spent and what they teach the estimate (RF56), all invented."""

from fractions import Fraction

from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.skeins_needed import ColorStitches, skein_need
from tramatrack.domain.spent_skeins import (
    SpentReport,
    adjustment_factor,
    change_spent,
    prefill,
    spent_report,
)
from tramatrack.domain.stash import Stock

RED = ("anchor", "901")
BLUE = ("anchor", "902")


def test_the_factor_adds_up_every_project() -> None:
    assert adjustment_factor([]) == 1
    assert adjustment_factor([SpentReport(8, 10)]) == Fraction(4, 5)
    assert adjustment_factor([SpentReport(8, 10), SpentReport(12, 10)]) == 1
    # Nothing spent says nothing, instead of asking for no thread at all.
    assert adjustment_factor([SpentReport(0, 10), SpentReport(3, 0)]) == 1


def test_only_the_colors_informed_are_compared() -> None:
    report = spent_report({RED: 3, BLUE: 9}, {RED: 4, BLUE: 2}, [RED])

    assert report == SpentReport(3, 4)
    assert spent_report({RED: 3}, {}, [RED]) == SpentReport(0, 0)


def test_the_estimate_asks_for_the_adjusted_share() -> None:
    stitches = [ColorStitches(RED, Fraction(17500))]
    setup = FabricSetup(14, 2)

    assert skein_need(stitches, setup).total == 12
    assert skein_need(stitches, setup, Fraction(1, 2)).total == 6


def test_the_window_starts_filled() -> None:
    assert prefill(2, 5, completed=False, informed=False) == 2
    assert prefill(0, 5, completed=False, informed=False) == 0
    assert prefill(2, 5, completed=True, informed=False) == 3
    assert prefill(0, 5, completed=True, informed=False) == 5
    assert prefill(2, 5, completed=True, informed=True) == 2


def test_a_spent_skein_leaves_the_stash_and_undo_gives_it_back() -> None:
    records, stock = change_spent((), 1, Stock(2, 1), take=True)
    assert (records, stock) == ((True,), Stock(1, 1))

    assert change_spent(records, 0, stock, take=True) == ((), Stock(2, 1))


def test_the_stash_never_goes_below_zero() -> None:
    records, stock = change_spent((), 3, Stock(1), take=True)
    assert (records, stock) == ((True, False, False), Stock(0))

    # The ones the stash did not have give nothing back.
    records, stock = change_spent(records, 1, stock, take=True)
    assert (records, stock) == ((True,), Stock(0))
    assert change_spent(records, 0, stock, take=True) == ((), Stock(1))


def test_without_taking_only_the_record_changes() -> None:
    records, stock = change_spent((True,), 3, Stock(4), take=False)

    assert (records, stock) == ((True, False, False), Stock(4))
