from collections.abc import Iterator

import pytest
from PySide6.QtWidgets import QApplication, QLabel

from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.responsive import MINIMUM_WINDOW, WrappingRow


@pytest.fixture
def window(qapp: QApplication) -> Iterator[MainWindow]:
    window = MainWindow()
    window.show()
    yield window
    window.close()


def test_the_window_shrinks_to_half_a_small_screen(
    qapp: QApplication, window: MainWindow
) -> None:
    window.resize(MINIMUM_WINDOW)
    qapp.processEvents()

    assert window.size() == MINIMUM_WINDOW
    assert window.sidebar.width() < 208


def test_groups_stack_when_they_do_not_fit(qapp: QApplication) -> None:
    row = WrappingRow(QLabel("Um grupo bem comprido"), QLabel("Outro grupo"))
    row.show()

    row.resize(600, 80)
    qapp.processEvents()
    assert not row.wrapped

    row.resize(120, 80)
    qapp.processEvents()
    assert row.wrapped
