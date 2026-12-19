"""The symbols that mark each color of a chart (RF18)."""

SYMBOLS: tuple[str, ...] = (
    "♥",
    "★",
    "●",
    "■",
    "▲",
    "◆",
    "✚",
    "✖",
    "☀",
    "☾",
    "♣",
    "♠",
    "♦",
    "♪",
    "▼",
    "◀",
    "▶",
    "✔",
)
"""Symbols that are easy to tell apart, in the order they are given out.

Only shapes found in the common system fonts (Segoe UI Symbol, DejaVu Sans).
"""


def symbol_for(position: int) -> str:
    """Return the symbol given to the color at a position of the first list.

    Once the symbols run out, colors get their number, so every color still
    has a symbol of its own.

    Args:
        position: Position of the color, from 0.

    Returns:
        A symbol different from the one of every other position.
    """
    if position < len(SYMBOLS):
        return SYMBOLS[position]
    return str(position + 1)


EXTRA_SYMBOLS: tuple[str, ...] = tuple(
    "○□△▽◇☆♡♢♤♧☂☎✂✈✿❀❖◉◐◑◒◓▣▤▥▦▧▨▩◈✦✧✱✶✪✸☺☻✓✗✘☑☒♀♂⚡⚙☁✉♫⌂♕♔♘"
)
"""More symbols the person can pick from, beyond the automatic ones (RF19)."""

CHOOSABLE_SYMBOLS: tuple[str, ...] = SYMBOLS + EXTRA_SYMBOLS
"""Every symbol offered when the person changes the symbol of a color."""
