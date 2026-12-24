from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from tramatrack.ui.main_window import MainWindow


def test_dialogs_are_readable(qapp: QApplication) -> None:
    window = MainWindow()
    box = QMessageBox(window)
    box.setText("Parabéns!")
    box.ensurePolished()

    palette = qapp.palette()
    assert palette.color(QPalette.ColorRole.Window).lightness() > 200
    assert palette.color(QPalette.ColorRole.Base).lightness() > 200
    assert palette.color(QPalette.ColorRole.WindowText).lightness() < 80
    assert "QDialog {" in window.styleSheet()
