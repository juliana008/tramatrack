"""Small widget factories shared by the screens."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton


def make_label(text: str, role: str | None = None) -> QLabel:
    """Create a label, optionally tagged with a style sheet role.

    Args:
        text: Text shown by the label.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new label.
    """
    label = QLabel(text)
    if role is not None:
        label.setProperty("role", role)
    return label


def make_button(text: str, role: str | None = None) -> QPushButton:
    """Create a push button, optionally tagged with a style sheet role.

    Args:
        text: Text shown on the button.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new button.
    """
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if role is not None:
        button.setProperty("role", role)
    return button
