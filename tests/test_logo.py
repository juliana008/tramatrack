from PySide6.QtWidgets import QApplication

from tramatrack.ui.logo import FULL_ICON_SVG, ICON_SIZES, app_icon, logo_pixmap
from tramatrack.ui.sidebar import Sidebar


def test_the_icon_has_every_size(qapp: QApplication) -> None:
    sizes = sorted(size.width() for size in app_icon().availableSizes())

    assert sizes == list(ICON_SIZES)


def test_the_logo_is_drawn(qapp: QApplication) -> None:
    image = logo_pixmap(FULL_ICON_SVG, 48).toImage()

    assert image.pixelColor(0, 0).alpha() == 0
    assert image.pixelColor(24, 24).name() != image.pixelColor(24, 6).name()


def test_the_sidebar_shows_the_logo(qapp: QApplication) -> None:
    assert not Sidebar().logo.pixmap().isNull()


def test_every_area_of_the_sidebar_has_an_icon(qapp: QApplication) -> None:
    sidebar = Sidebar()

    assert all(not button.icon().isNull() for button in sidebar.buttons.values())
