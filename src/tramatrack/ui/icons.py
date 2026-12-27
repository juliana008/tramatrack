"""Line icons of the sidebar, as drawn in the approved prototype."""

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from tramatrack.ui.screens import Screen
from tramatrack.ui.style import MUTED, TEXT

ICON_PX = 18
GAP_PX = 6
"""Empty space kept to the right of each icon, before the text."""

ICON_SIZE = QSize(ICON_PX + GAP_PX, ICON_PX)

_SHAPES = {
    Screen.PROJECTS: (
        '<rect x="3" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="3" width="7" height="7" rx="1.5"/>'
        '<rect x="3" y="14" width="7" height="7" rx="1.5"/>'
        '<rect x="14" y="14" width="7" height="7" rx="1.5"/>'
    ),
    Screen.GALLERY: (
        '<rect x="3" y="4" width="18" height="16" rx="2"/>'
        '<circle cx="8.5" cy="9.5" r="1.5"/><path d="M4 18l6-6 4 4 3-3 4 4"/>'
    ),
    Screen.THREADS: (
        '<path d="M6 4h12M6 20h12"/><rect x="8" y="4" width="8" height="16" rx="1"/>'
        '<path d="M8 9l8 2M8 13l8 2"/>'
    ),
    Screen.TRASH: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/>',
    Screen.SETTINGS: (
        '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3'
        'M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1"/>'
    ),
    Screen.HELP: (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .8-1 1.5V14"/>'
        '<path d="M12 17.5v.5"/>'
    ),
}


def _pixmap(shapes: str, color: str) -> QPixmap:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.7">{shapes}</svg>'
    )
    ratio = 2
    pixmap = QPixmap(ICON_SIZE * ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = ICON_PX * ratio
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, side, side))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def nav_icon(screen: Screen, muted: bool = False) -> QIcon:
    """Return the icon of one area of the sidebar.

    Args:
        screen: One of the areas of the sidebar.
        muted: Whether the icon is gray until its area is the current one.

    Returns:
        The icon.
    """
    icon = QIcon()
    off = MUTED if muted else TEXT
    icon.addPixmap(_pixmap(_SHAPES[screen], off), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(_pixmap(_SHAPES[screen], TEXT), QIcon.Mode.Normal, QIcon.State.On)
    return icon
