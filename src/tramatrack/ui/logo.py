"""The TramaTrack logo, drawn as in the approved prototype (page "Ícone do app").

A cross stitch over the fabric. From 48 pixels up it shows the holes of the
fabric; smaller, only the cross, so it stays sharp.
"""

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from tramatrack.ui.style import SIDEBAR

ICON_SIZES = (16, 32, 48, 64, 128, 256)
"""Sizes of the application icon."""

SMALL_UP_TO = 32
"""Icons up to this size show only the cross."""

_TILE = "#FBF8F3"

_HOLES = "".join(
    f'<circle cx="{x}" cy="{y}" r="1"/>'
    for x, y in (
        (3, 3),
        (7, 3),
        (17, 3),
        (21, 3),
        (3, 7),
        (21, 7),
        (3, 17),
        (21, 17),
        (3, 21),
        (7, 21),
        (17, 21),
        (21, 21),
        (7, 7),
        (17, 7),
        (7, 17),
        (17, 17),
    )
)


def _svg(body: str) -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">' + body + "</svg>"
    )


def _stitch(background: str) -> str:
    """The holes of the fabric and the cross, over a background of one color."""
    return (
        f'<g fill="#8C8172">{_HOLES}</g>'
        '<g fill="none" stroke-linecap="round">'
        '<path d="M7.3 16.7L16.7 7.3" stroke="#7E3A1F" stroke-width="3.2"/>'
        f'<path d="M7.3 7.3L16.7 16.7" stroke="{background}" stroke-width="5.2"/>'
        '<path d="M7.3 7.3L16.7 16.7" stroke="#A04A28" stroke-width="3.2"/>'
        '<path d="M8.2 7.5L16.4 15.7" stroke="#D48A68" stroke-width="0.7"/>'
        "</g>"
    )


MARK_SVG = _svg(_stitch(SIDEBAR))
"""The logo without a tile, to sit on the sidebar."""

FULL_ICON_SVG = _svg(
    f'<rect x="0.5" y="0.5" width="23" height="23" rx="5.2" fill="{_TILE}" '
    'stroke="#E1D7C6" stroke-width="0.3"/>'
    f'<g transform="translate(2.4 2.4) scale(0.8)">{_stitch(_TILE)}</g>'
)

SMALL_ICON_SVG = _svg(
    f'<rect x="0.5" y="0.5" width="23" height="23" rx="5.2" fill="{_TILE}" '
    'stroke="#E1D7C6" stroke-width="0.45"/>'
    '<g fill="none" stroke-linecap="round">'
    '<path d="M5.5 18.5L18.5 5.5" stroke="#7E3A1F" stroke-width="4.4"/>'
    f'<path d="M5.5 5.5L18.5 18.5" stroke="{_TILE}" stroke-width="7"/>'
    '<path d="M5.5 5.5L18.5 18.5" stroke="#A04A28" stroke-width="4.4"/>'
    "</g>"
)


def logo_pixmap(svg: str, size: int, ratio: float = 1.0) -> QPixmap:
    """Draw one of the logo drawings as a square image.

    Args:
        svg: The drawing.
        size: Side in logical pixels.
        ratio: Device pixels per logical pixel, to stay sharp on dense screens.

    Returns:
        The image, transparent around the drawing.
    """
    pixels = round(size * ratio)
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, pixels, pixels))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def app_icon() -> QIcon:
    """Return the application icon in every size."""
    icon = QIcon()
    for size in ICON_SIZES:
        svg = SMALL_ICON_SVG if size <= SMALL_UP_TO else FULL_ICON_SVG
        icon.addPixmap(logo_pixmap(svg, size))
    return icon
