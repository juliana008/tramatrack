"""Keep the app light, as the prototype, also when the system is in dark mode."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from tramatrack.ui.focus_ring import install_focus_ring
from tramatrack.ui.style import BACKGROUND, FOCUS, MUTED, SURFACE, TEXT


def apply_light_theme(app: QApplication) -> None:
    """Give every window light colors, dark text and a keyboard focus ring.

    Without this a system in dark mode paints dialogs and fields black, under
    the dark text of the app's style sheet.

    Args:
        app: The running application.
    """
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    palette = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, BACKGROUND),
        (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Base, "#FFFFFF"),
        (QPalette.ColorRole.AlternateBase, SURFACE),
        (QPalette.ColorRole.Text, TEXT),
        (QPalette.ColorRole.Button, SURFACE),
        (QPalette.ColorRole.ButtonText, TEXT),
        (QPalette.ColorRole.ToolTipBase, SURFACE),
        (QPalette.ColorRole.ToolTipText, TEXT),
        (QPalette.ColorRole.PlaceholderText, MUTED),
        (QPalette.ColorRole.Highlight, FOCUS),
        (QPalette.ColorRole.HighlightedText, "#FFFFFF"),
    ):
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    install_focus_ring(app)
