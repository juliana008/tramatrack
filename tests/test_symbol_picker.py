from PySide6.QtGui import QRawFont
from PySide6.QtWidgets import QApplication

from tramatrack.domain.symbols import CHOOSABLE_SYMBOLS, SYMBOLS
from tramatrack.ui.symbol_picker import SYMBOL_FONT


def test_choosable_symbols_are_unique_and_include_the_automatic_ones() -> None:
    assert len(set(CHOOSABLE_SYMBOLS)) == len(CHOOSABLE_SYMBOLS)
    assert set(SYMBOLS) <= set(CHOOSABLE_SYMBOLS)
    assert len(CHOOSABLE_SYMBOLS) > len(SYMBOLS)


def test_the_font_draws_every_choosable_symbol(qapp: QApplication) -> None:
    font = QRawFont.fromFont(SYMBOL_FONT)

    missing = [s for s in CHOOSABLE_SYMBOLS if not font.supportsCharacter(ord(s))]

    assert missing == []
