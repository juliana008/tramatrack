"""Application entry point."""

import sys

from PySide6.QtWidgets import QApplication

from tramatrack.application.chart_import import ImportChart
from tramatrack.application.color_identification import IdentifyColors
from tramatrack.application.folders import ManageFolders
from tramatrack.application.grid_detection import DetectGrid
from tramatrack.application.projects import ManageProjects
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.image_reader import ImageChartReader
from tramatrack.infrastructure.opencv_color_reader import OpenCvColorReader
from tramatrack.infrastructure.opencv_grid_detector import OpenCvGridDetector
from tramatrack.infrastructure.pdf_reader import PdfChartReader
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.main_window import MainWindow


def main() -> None:
    """Start the application and open the main window."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv)
    app.setApplicationName("TramaTrack")
    data_folder = DataFolder.default()
    with Database.open(data_folder.database_path) as database:
        project_repository = SqliteProjectRepository(database)
        window = MainWindow(
            ManageProjects(project_repository, ProjectChartFiles(data_folder)),
            ManageFolders(SqliteFolderRepository(database), project_repository),
            ImportChart([ImageChartReader(), PdfChartReader()]),
            grid_detector=DetectGrid(OpenCvGridDetector()),
            color_identifier=IdentifyColors(OpenCvColorReader()),
        )
        window.show()
        code = app.exec()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
