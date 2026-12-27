"""Application entry point."""

import ctypes
import sys

from PySide6.QtWidgets import QApplication

from tramatrack import __version__
from tramatrack.application.backup import ManageBackups
from tramatrack.application.chart_import import ImportChart
from tramatrack.application.charts import (
    ChangeChartThread,
    CreateProjectFromChart,
    OpenChart,
)
from tramatrack.application.color_identification import IdentifyColors
from tramatrack.application.folders import ManageFolders
from tramatrack.application.grid_detection import DetectGrid
from tramatrack.application.photos import ManagePhotos
from tramatrack.application.progress import KeepProgress, MeasureProgress
from tramatrack.application.projects import ManageProjects
from tramatrack.application.sessions import TimeSession
from tramatrack.application.settings import ManageSettings
from tramatrack.application.shopping_list import SaveShoppingList
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.spent_skeins import ManageSpentSkeins
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.application.updates import ManageUpdates
from tramatrack.application.view_state import KeepViewState
from tramatrack.infrastructure.bundled_threads import (
    BundledThreadRepository,
    read_installed_threads,
)
from tramatrack.infrastructure.csv_thread_catalog import CsvThreadCatalogReader
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.github_releases import GithubReleaseSource
from tramatrack.infrastructure.image_reader import ImageChartReader
from tramatrack.infrastructure.opencv_color_reader import OpenCvColorReader
from tramatrack.infrastructure.opencv_grid_detector import OpenCvGridDetector
from tramatrack.infrastructure.pdf_code_table import PdfCodeTableReader
from tramatrack.infrastructure.pdf_reader import PdfChartReader
from tramatrack.infrastructure.pdf_thread_catalog import PdfThreadCatalogReader
from tramatrack.infrastructure.pdf_thread_table import (
    FirstCatalogReader,
    PdfThreadTableReader,
)
from tramatrack.infrastructure.photo_files import ProjectPhotoFiles
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_backup_store import SqliteBackupStore
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_photo_repository import SqlitePhotoRepository
from tramatrack.infrastructure.sqlite_progress_repository import (
    SqliteProgressRepository,
)
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.infrastructure.sqlite_session_repository import (
    SqliteSessionRepository,
)
from tramatrack.infrastructure.sqlite_settings_repository import (
    SqliteSettingsRepository,
)
from tramatrack.infrastructure.sqlite_spent_repository import SqliteSpentRepository
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_thread_repository import SqliteThreadRepository
from tramatrack.infrastructure.sqlite_view_state_repository import (
    SqliteViewStateRepository,
)
from tramatrack.infrastructure.text_file_writer import Utf8TextFileWriter
from tramatrack.infrastructure.update_installer import WindowsUpdateInstaller
from tramatrack.infrastructure.zip_backup_archive import ZipBackupArchive
from tramatrack.ui.logo import app_icon
from tramatrack.ui.main_window import MainWindow


def main() -> None:
    """Start the application and open the main window."""
    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv)
    app.setApplicationName("TramaTrack")
    if sys.platform == "win32":
        # Without an id of its own, the taskbar shows the icon of Python.
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TramaTrack")
    app.setWindowIcon(app_icon())
    data_folder = DataFolder.default()
    with Database.open(data_folder.database_path) as database:
        project_repository = SqliteProjectRepository(database)
        files = ProjectChartFiles(data_folder)
        photo_repository = SqlitePhotoRepository(database)
        photo_files = ProjectPhotoFiles(data_folder)
        chart_repository = SqliteChartRepository(database)
        progress_repository = SqliteProgressRepository(database)
        projects = ManageProjects(
            project_repository,
            files,
            percent_of=MeasureProgress(chart_repository, progress_repository).percent,
            photos=photo_repository,
            photo_files=photo_files,
        )
        projects.purge_expired()
        folder_repository = SqliteFolderRepository(database)
        folders = ManageFolders(folder_repository, project_repository)
        session_repository = SqliteSessionRepository(database)
        view_repository = SqliteViewStateRepository(database)
        stash_repository = SqliteStashRepository(database)
        settings = ManageSettings(SqliteSettingsRepository(database))
        spent_repository = SqliteSpentRepository(database)
        thread_repository = BundledThreadRepository(
            SqliteThreadRepository(database), read_installed_threads()
        )
        spent_skeins = ManageSpentSkeins(
            project_repository,
            chart_repository,
            progress_repository,
            spent_repository,
            stash_repository,
            thread_repository,
            settings.default_fabric_setup,
        )
        window = MainWindow(
            projects,
            folders,
            ImportChart([ImageChartReader(), PdfChartReader()]),
            grid_detector=DetectGrid(OpenCvGridDetector()),
            color_identifier=IdentifyColors(OpenCvColorReader()),
            project_creator=CreateProjectFromChart(
                projects, folders, files, chart_repository
            ),
            chart_opener=OpenChart(chart_repository),
            progress_keeper=KeepProgress(progress_repository),
            view_keeper=KeepViewState(view_repository),
            session_timer=TimeSession(session_repository),
            backups=ManageBackups(
                project_repository,
                folder_repository,
                chart_repository,
                progress_repository,
                session_repository,
                view_repository,
                stash_repository,
                spent_repository,
                files,
                photo_repository,
                photo_files,
                SqliteBackupStore(database),
                ZipBackupArchive(),
            ),
            settings=settings,
            data_folder=data_folder.root,
            thread_changer=ChangeChartThread(chart_repository),
            thread_catalog=ManageThreadCatalog(
                FirstCatalogReader(
                    [
                        CsvThreadCatalogReader(),
                        PdfThreadTableReader(),
                        PdfThreadCatalogReader(),
                        PdfCodeTableReader(),
                    ]
                ),
                thread_repository,
                settings.main_brand,
            ),
            stash=ManageStash(stash_repository),
            skein_counter=CountSkeinsNeeded(
                project_repository,
                chart_repository,
                progress_repository,
                settings.default_fabric_setup,
                spent_skeins.adjustment,
            ),
            spent_skeins=spent_skeins,
            list_saver=SaveShoppingList(Utf8TextFileWriter()),
            photos=ManagePhotos(project_repository, photo_repository, photo_files),
            updates=ManageUpdates(
                __version__, GithubReleaseSource(), WindowsUpdateInstaller()
            ),
        )
        window.show()
        window.check_for_updates()
        window.welcome_on_first_run()
        code = app.exec()
    raise SystemExit(code)


if __name__ == "__main__":
    main()
