"""Application entry point."""

import sys

from PySide6.QtWidgets import QApplication

from tramatrack.ui.main_window import MainWindow


def main() -> None:
    """Start the application and open the main window."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv)
    app.setApplicationName("TramaTrack")
    window = MainWindow()
    window.show()
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
