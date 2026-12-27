"""Main window: navigation between the screens of the approved prototype."""

import sqlite3
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, date, datetime
from fractions import Fraction
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QMessageBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.backup import ManageBackups
from tramatrack.application.chart_import import (
    ChartFileError,
    ChartImage,
    ImportChart,
    PagesNotJoinedError,
    UnsupportedFormatError,
)
from tramatrack.application.charts import (
    ChangeChartThread,
    CreateProjectFromChart,
    OpenChart,
)
from tramatrack.application.color_identification import (
    ColorReading,
    IdentifyColors,
)
from tramatrack.application.folders import ManageFolders
from tramatrack.application.grid_detection import DetectGrid, GridNotFoundError
from tramatrack.application.photos import ManagePhotos
from tramatrack.application.progress import KeepProgress
from tramatrack.application.projects import ManageProjects
from tramatrack.application.sessions import TimeSession
from tramatrack.application.settings import ManageSettings, TextSize
from tramatrack.application.shopping_list import SaveShoppingList
from tramatrack.application.skeins_needed import CountSkeinsNeeded
from tramatrack.application.spent_skeins import ManageSpentSkeins
from tramatrack.application.stash import ManageStash
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.application.updates import ManageUpdates
from tramatrack.application.view_state import KeepViewState
from tramatrack.domain.color_carry import carry_choices
from tramatrack.domain.color_list import ColorList, InvalidMergeError
from tramatrack.domain.colors import Rgb, Sensitivity
from tramatrack.domain.equivalents import default_equivalent_brand
from tramatrack.domain.fabric_setup import DEFAULT_FABRIC_SETUP, FabricSetup
from tramatrack.domain.folder import (
    DuplicateFolderNameError,
    InvalidFolderNameError,
    same_folder_name,
)
from tramatrack.domain.grid import Grid
from tramatrack.domain.history import SessionHistory
from tramatrack.domain.project import InvalidProjectNameError, Project
from tramatrack.domain.skeins_needed import (
    ColorStitches,
    skein_need,
    stitches_left,
)
from tramatrack.domain.stitch_chart import StitchChart
from tramatrack.domain.threads import ANCHOR, DMC, Thread, find_thread
from tramatrack.ui.backup_presenter import BackupPresenter
from tramatrack.ui.brand_dialogs import EquivalentDialog
from tramatrack.ui.chart_preview import ChartPreview, ChartPreviews
from tramatrack.ui.credit_dialog import CreditDialog
from tramatrack.ui.doubt_review_dialog import DoubtReviewDialog
from tramatrack.ui.folder_name_dialog import FolderNameDialog
from tramatrack.ui.gallery_page import GalleryPage
from tramatrack.ui.gallery_presenter import GalleryPresenter
from tramatrack.ui.grid_calibration_dialog import GridCalibrationDialog
from tramatrack.ui.help_page import HelpPage
from tramatrack.ui.history_page import HistoryPage
from tramatrack.ui.logo import app_icon
from tramatrack.ui.projects_presenter import ProjectsPresenter
from tramatrack.ui.responsive import MINIMUM_WINDOW, NARROW_PAGE
from tramatrack.ui.screens import (
    ImportWizard,
    ProjectPage,
    ProjectsPage,
    Screen,
)
from tramatrack.ui.settings_page import SettingsPage
from tramatrack.ui.sidebar import Sidebar
from tramatrack.ui.spent_presenter import SpentPresenter
from tramatrack.ui.style import style_sheet
from tramatrack.ui.theme import apply_light_theme
from tramatrack.ui.thread_picker import ThreadPicker
from tramatrack.ui.threads_page import ThreadsPage
from tramatrack.ui.threads_presenter import ThreadsPresenter
from tramatrack.ui.trash_page import TrashPage
from tramatrack.ui.trash_presenter import TrashPresenter
from tramatrack.ui.update_notice import UpdateNotice
from tramatrack.ui.updates_presenter import UpdatesPresenter
from tramatrack.ui.welcome_dialog import WelcomeDialog
from tramatrack.ui.widgets import wait_cursor

TEXT_SCALES = {TextSize.NORMAL: 1.0, TextSize.LARGE: 1.1, TextSize.LARGER: 1.2}

PROJECT_NOT_SAVED = "Não foi possível salvar o projeto"
PROJECT_NOT_SAVED_FIX = (
    "Verifique se há espaço livre no disco e se o arquivo do gráfico continua "
    "no mesmo lugar, e clique em “Criar projeto” de novo. O que você conferiu "
    "continua aqui."
)

VIEW_SAVE_DELAY_MS = 500
"""How long the zoom and position must rest before they are saved."""

SESSION_SAVE_INTERVAL_MS = 60_000
"""How often the time of the open session is saved, in case of a crash."""

SESSION_REFRESH_INTERVAL_MS = 1_000
"""How often the session time in the footer is brought up to date."""

SIDEBAR_SCREENS = frozenset(
    {
        Screen.PROJECTS,
        Screen.GALLERY,
        Screen.THREADS,
        Screen.TRASH,
        Screen.SETTINGS,
        Screen.HELP,
    }
)


class MainWindow(QMainWindow):
    """Top-level window of TramaTrack.

    The sidebar areas share the window with the sidebar. The import wizard,
    the project screen and its history take the whole window.
    """

    def __init__(
        self,
        projects: ManageProjects | None = None,
        folders: ManageFolders | None = None,
        chart_importer: ImportChart | None = None,
        choose_file: Callable[[], Path | None] | None = None,
        calibrate: Callable[[ChartImage, Grid], Grid | None] | None = None,
        grid_detector: DetectGrid | None = None,
        color_identifier: IdentifyColors | None = None,
        ask_first_page: Callable[[Path], bool] | None = None,
        project_creator: CreateProjectFromChart | None = None,
        chart_opener: OpenChart | None = None,
        progress_keeper: KeepProgress | None = None,
        view_keeper: KeepViewState | None = None,
        session_timer: TimeSession | None = None,
        backups: ManageBackups | None = None,
        choose_backup_target: Callable[[str], Path | None] | None = None,
        choose_backup: Callable[[], Path | None] | None = None,
        ask_folder_name: Callable[[], str | None] | None = None,
        settings: ManageSettings | None = None,
        data_folder: Path | None = None,
        thread_catalog: ManageThreadCatalog | None = None,
        choose_catalog: Callable[[], Path | None] | None = None,
        thread_changer: ChangeChartThread | None = None,
        stash: ManageStash | None = None,
        skein_counter: CountSkeinsNeeded | None = None,
        list_saver: SaveShoppingList | None = None,
        choose_list_target: Callable[[str], Path | None] | None = None,
        spent_skeins: ManageSpentSkeins | None = None,
        photos: ManagePhotos | None = None,
        choose_photos: Callable[[], list[Path]] | None = None,
        updates: ManageUpdates | None = None,
    ) -> None:
        """Build the window and show the Projetos area.

        Args:
            projects: Use cases for projects. Without them the Projetos
                screen only shows its empty state.
            folders: Use cases for folders, needed together with projects.
            chart_importer: Use case that reads the chart file. Without it
                the import wizard opens without asking for a file.
            choose_file: Asks the person for a file, or returns None when
                they cancel. Defaults to the system file dialog.
            calibrate: Lets the person place the grid by hand, starting from
                a grid, and returns the result or None on cancel. Defaults
                to the calibration dialog.
            grid_detector: Use case that finds the grid of a new chart. Without
                it the person always places the grid by hand.
            color_identifier: Use case that finds the colors of the chart once
                its grid is confirmed. Without it the Cores step stays empty.
            ask_first_page: Asks whether to import only the first page when
                the pages of a PDF cannot be joined. Defaults to a question
                box.
            project_creator: Use case that creates the project and saves its
                chart when the import ends. Without it the last step only
                opens the project screen.
            chart_opener: Use case that loads the chart saved in a project.
            progress_keeper: Use case that loads and saves the stitches done,
                on every change. Without it nothing is saved.
            view_keeper: Use case that loads and saves the view mode, zoom,
                position and active color of each project. Without it the
                view is not restored.
            session_timer: Use case that times the embroidery session while a
                project is open. Without it no session is recorded.
            backups: Use cases to export and import backups. Without them the
                backup buttons do nothing.
            choose_backup_target: Asks where to save a backup, given the
                suggested name. Defaults to the system file dialog.
            choose_backup: Asks for the backup to import. Defaults to the
                system file dialog.
            ask_folder_name: Asks the name of a folder created during the
                import, or returns None when they cancel. Defaults to an
                input dialog.
            settings: Preferences of the person. Without them nothing is
                remembered.
            data_folder: Where the projects are saved, shown in
                Configurações.
            thread_catalog: Use cases for the thread catalog. Without them
                the Linhas screen only shows its empty state.
            choose_catalog: Asks for the catalog to import. Defaults to the
                system file dialog.
            thread_changer: Use case that changes the thread of a color of a
                saved project. Without it nothing changes.
            stash: Use cases for the skeins the person has. Without them the
                Linhas screen counts nothing.
            skein_counter: Use case that counts the skeins the open projects
                ask for. Without it the Linhas screen shows none.
            list_saver: Use case that saves the shopping list. Without it the
                list can only be copied.
            choose_list_target: Asks where to save the shopping list. Defaults
                to the system file dialog.
            spent_skeins: Use cases for the skeins spent. Without them nothing
                is recorded and the estimates are not adjusted.
            photos: Use cases for the photos. Without them no photo is added
                and the Galeria screen stays empty.
            choose_photos: Asks for the photos to add to a project. Defaults to
                the system file dialog.
            updates: Use cases for new versions of the app. Without them only
                the installed version is shown.
        """
        super().__init__()
        self._ask_folder_name = ask_folder_name or self._folder_name_dialog
        self.setWindowTitle("TramaTrack")
        self.setWindowIcon(app_icon())
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_light_theme(app)
        self._settings = settings
        size = TextSize.NORMAL if settings is None else settings.text_size()
        self.setStyleSheet(style_sheet(TEXT_SCALES[size]))
        self.resize(1366, 768)
        self.setMinimumSize(MINIMUM_WINDOW)

        self.sidebar = Sidebar()
        self.sidebar.set_text_scale(TEXT_SCALES[size])
        self.projects_page = ProjectsPage()
        self.gallery_page = GalleryPage()
        self.threads_page = ThreadsPage()
        self.import_wizard = ImportWizard()
        self.project_page = ProjectPage()
        self.history_page = HistoryPage()
        self.trash_page = TrashPage()
        self.settings_page = SettingsPage()
        self.settings_page.show_text_size(size)
        self.settings_page.show_fabric_setup(self._default_fabric_setup())
        self.settings_page.show_swatch_symbols(
            settings is not None and bool(settings.swatch_symbols())
        )
        if data_folder is not None:
            self.settings_page.show_data_folder(data_folder)
        self.help_page = HelpPage()
        self._pages: dict[Screen, QWidget] = {
            Screen.PROJECTS: self.projects_page,
            Screen.GALLERY: self.gallery_page,
            Screen.THREADS: self.threads_page,
            Screen.TRASH: self.trash_page,
            Screen.SETTINGS: self.settings_page,
            Screen.HELP: self.help_page,
            Screen.IMPORT: self.import_wizard,
            Screen.PROJECT: self.project_page,
            Screen.HISTORY: self.history_page,
        }

        self._areas = QStackedWidget()
        self._root = QStackedWidget()
        self._shell = QWidget()
        shell_layout = QHBoxLayout(self._shell)
        shell_layout.setContentsMargins(0, 0, 0, 0)
        shell_layout.setSpacing(0)
        shell_layout.addWidget(self.sidebar)
        # A new version is told above the areas, not in the middle of an import
        # or of the embroidery.
        self.update_notice = UpdateNotice()
        content = QVBoxLayout()
        content.setSpacing(0)
        content.addWidget(self.update_notice)
        content.addWidget(self._areas, 1)
        shell_layout.addLayout(content, 1)
        self._root.addWidget(self._shell)
        for screen, page in self._pages.items():
            target = self._areas if screen in SIDEBAR_SCREENS else self._root
            target.addWidget(page)
        self.setCentralWidget(self._root)

        self._chart_importer = chart_importer
        self._choose_file = choose_file or self._ask_for_file
        self._ask_first_page = ask_first_page or self._ask_first_page_box
        self.imported_chart: ChartImage | None = None
        self.imported_path: Path | None = None
        self.grid: Grid | None = None
        self._typed_size: tuple[int, int] | None = None
        self._guess: Grid | None = None
        self._grid_detector = grid_detector
        self._color_identifier = color_identifier
        self.color_reading: ColorReading | None = None
        self.color_list: ColorList | None = None
        self._colors_before: ColorList | None = None
        self._read_grid: Grid | None = None
        self._import_stitches: tuple[ColorStitches, ...] = ()
        self._import_factor = Fraction(1)
        self._details_filled = False
        self._spent_skeins = spent_skeins
        self.spent_presenter = (
            None if spent_skeins is None else SpentPresenter(spent_skeins, self)
        )
        self.doubt_dialog: DoubtReviewDialog | None = None
        self._calibrate = calibrate or self._ask_calibration
        self._current = Screen.PROJECTS
        self._projects = projects
        self._folders = folders
        self._project_creator = project_creator
        self._chart_opener = chart_opener
        self._progress_keeper = progress_keeper
        self._view_keeper = view_keeper
        self._view_loading = False
        self._view_save_timer = QTimer(self)
        self._view_save_timer.setSingleShot(True)
        self._view_save_timer.setInterval(VIEW_SAVE_DELAY_MS)
        self._view_save_timer.timeout.connect(self._save_view)
        self._session_timer = session_timer
        self._session_save_timer = QTimer(self)
        self._session_save_timer.setInterval(SESSION_SAVE_INTERVAL_MS)
        self._session_save_timer.timeout.connect(self._save_session)
        self._session_refresh_timer = QTimer(self)
        self._session_refresh_timer.setInterval(SESSION_REFRESH_INTERVAL_MS)
        self._session_refresh_timer.timeout.connect(self._show_session)
        self.chart: StitchChart | None = None
        self._complete = False
        self._project: Project | None = None
        self._projects_presenter: ProjectsPresenter | None = None
        self._trash_presenter: TrashPresenter | None = None
        previews = None if chart_opener is None else ChartPreviews(chart_opener.run)
        self._gallery_presenter = (
            None if photos is None else GalleryPresenter(self.gallery_page, photos)
        )
        if projects is not None and folders is not None:
            self._trash_presenter = TrashPresenter(
                self.trash_page, projects, folders, previews
            )
            self._projects_presenter = ProjectsPresenter(
                self.projects_page,
                projects,
                folders,
                self._open_project,
                previews,
                self._default_fabric_setup,
                photos,
                choose_photos,
            )
        self._backup_presenter = (
            None
            if backups is None
            else BackupPresenter(
                self.settings_page,
                self.projects_page,
                backups,
                choose_backup_target,
                choose_backup,
            )
        )
        self._thread_catalog = thread_catalog
        self._thread_changer = thread_changer
        self.thread_picker: ThreadPicker | None = None
        self._threads_presenter = (
            None
            if thread_catalog is None
            else ThreadsPresenter(
                self.threads_page,
                thread_catalog,
                choose_catalog,
                stash,
                skein_counter,
                list_saver,
                choose_list_target,
                self._equivalent_brand,
                settings,
            )
        )
        self.updates_presenter = (
            None
            if updates is None
            else UpdatesPresenter(
                self.update_notice,
                self.settings_page,
                updates,
                self._import_open,
                self.close,
                self,
            )
        )
        self._show_brand_settings()
        self._connect()
        self.show_screen(Screen.PROJECTS)

    def check_for_updates(self) -> None:
        """Look for a new version in the background."""
        if self.updates_presenter is not None:
            self.updates_presenter.check()

    def _import_open(self) -> bool:
        """Whether a chart is being imported and is not a project yet."""
        return self._current == Screen.IMPORT and self.imported_chart is not None

    def welcome_on_first_run(self) -> None:
        """Explain how to import, the first time the app is opened."""
        if self._settings is None or self._settings.welcome_seen():
            return
        self._settings.mark_welcome_seen()
        self.show_welcome()

    def show_welcome(self) -> None:
        """Explain how to import a chart and start one when asked."""
        if WelcomeDialog(self).exec() == QDialog.DialogCode.Accepted:
            self._open_import()

    def _change_text_size(self, size: TextSize) -> None:
        if self._settings is not None:
            self._settings.set_text_size(size)
        self.setStyleSheet(style_sheet(TEXT_SCALES[size]))
        self.sidebar.set_text_scale(TEXT_SCALES[size])

    def _default_fabric_setup(self) -> FabricSetup:
        if self._settings is None:
            return DEFAULT_FABRIC_SETUP
        return self._settings.default_fabric_setup()

    def _change_default_fabric_setup(self, setup: object) -> None:
        if self._settings is not None and isinstance(setup, FabricSetup):
            self._settings.set_default_fabric_setup(setup)

    def _main_brand(self) -> str:
        catalog = self._thread_catalog
        return ANCHOR if catalog is None else catalog.main_brand()

    def _equivalent_brand(self) -> str:
        """Return the brand of the equivalents, or an empty text for none."""
        main = self._main_brand()
        if self._settings is None:
            return default_equivalent_brand(main)
        return self._settings.equivalent_brand(main)

    def _show_brand_settings(self) -> None:
        catalog = self._thread_catalog
        brands = (ANCHOR, DMC) if catalog is None else catalog.brands()
        self.settings_page.show_brands(
            brands, self._main_brand(), self._equivalent_brand()
        )

    def _change_main_brand(self, brand: str) -> None:
        """Change the main brand and ask which equivalents to show."""
        if self._settings is None or brand == self._main_brand():
            return
        self._settings.set_main_brand(brand)
        dialog = EquivalentDialog(self._equivalent_brand(), brand, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._settings.set_equivalent_brand(dialog.chooser.brand)
        dialog.deleteLater()
        self._show_brand_settings()
        if self._threads_presenter is not None:
            self._threads_presenter.open_main_tab()

    def _change_equivalent_brand(self, brand: str) -> None:
        if self._settings is not None:
            self._settings.set_equivalent_brand(brand)

    def _change_swatch_symbols(self, show: bool) -> None:
        if self._settings is not None:
            self._settings.set_swatch_symbols(show)

    def _swatch_symbols(self) -> bool:
        """Whether to show symbols on the color samples, asking the first time."""
        if self._settings is None:
            return False
        show = self._settings.swatch_symbols()
        if show is None:
            show = self._ask_swatch_symbols()
            self._change_swatch_symbols(show)
            self.settings_page.show_swatch_symbols(show)
        return show

    def _ask_swatch_symbols(self) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle("Conferir pontos")
        box.setText("Quer ver os símbolos nas amostras de cor?")
        box.setInformativeText(
            "O símbolo de cada cor aparece nos quadradinhos de teste, o que "
            "ajuda quem confunde cores. Dá para mudar depois em Configurações."
        )
        no = box.addButton("Sem símbolos", QMessageBox.ButtonRole.RejectRole)
        yes = box.addButton("Mostrar símbolos", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(no)
        box.setEscapeButton(no)
        box.exec()
        return box.clickedButton() is yes

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Narrow the sidebar in a small window.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        self.sidebar.set_narrow(self.width() < NARROW_PAGE)

    @property
    def current_screen(self) -> Screen:
        """Screen shown right now."""
        return self._current

    def show_screen(self, screen: Screen) -> None:
        """Show a screen.

        Args:
            screen: Screen to show.
        """
        if screen == Screen.THREADS and self._threads_presenter is not None:
            # The stash and the projects may have changed meanwhile.
            self._threads_presenter.refresh()
        if screen == Screen.SETTINGS:
            # A brand may have been imported meanwhile.
            self._show_brand_settings()
        if screen in SIDEBAR_SCREENS:
            self.threads_page.set_back(None)
            self.sidebar.select(screen)
            self._areas.setCurrentWidget(self._pages[screen])
            self._root.setCurrentWidget(self._shell)
        else:
            self._root.setCurrentWidget(self._pages[screen])
        self._current = screen

    def _open_project(self, project_id: int) -> None:
        if self._projects is not None:
            project = self._projects.open(project_id)
            self._project = project
            self.chart = (
                self._chart_opener.run(project_id)
                if self._chart_opener is not None
                else None
            )
            if self.chart is not None and self._thread_catalog is not None:
                self.chart = self.chart.spelled_as(self._thread_catalog.all_threads())
            self.project_page.show_project(project.name, project.designer)
        self.show_screen(Screen.PROJECT)
        progress = None
        if (
            self.chart is not None
            and self._project is not None
            and self._progress_keeper is not None
        ):
            progress = self._progress_keeper.open(self._project.id, self.chart)
        view = None
        if self._view_keeper is not None and self._project is not None:
            try:
                view = self._view_keeper.open(self._project.id)
            except sqlite3.Error:
                view = None
        self._view_loading = True
        try:
            self.project_page.show_chart(self.chart, progress, view)
        finally:
            self._view_loading = False
        # A chart opened already finished is not announced again.
        self._complete = self._is_complete()
        self._start_session()

    def _open_history(self) -> None:
        """Show the history of the open project, up to this moment."""
        history = SessionHistory()
        if self._session_timer is not None and self._project is not None:
            with suppress(sqlite3.Error):
                history = self._session_timer.history(self._project.id)
        progress = self.project_page.chart_view.progress
        self.history_page.show_history(
            "" if self._project is None else self._project.name,
            history,
            date.today(),
            progress=None if progress is None else progress.count_all(),
        )
        self.show_screen(Screen.HISTORY)

    def _open_area(self, screen: Screen) -> None:
        """Open an area from the sidebar, which leaves the open project."""
        self._end_session()
        if screen == Screen.PROJECTS and self._projects_presenter is not None:
            self._projects_presenter.refresh()
        if screen == Screen.GALLERY and self._gallery_presenter is not None:
            self._gallery_presenter.open()
        if screen == Screen.TRASH and self._trash_presenter is not None:
            self._trash_presenter.open()
        if screen == Screen.SETTINGS:
            self.settings_page.toast.hide()
            self.check_for_updates()
        self.show_screen(screen)

    def _start_session(self) -> None:
        """Start timing the project just opened, when it has a chart."""
        self._end_session()
        if self._session_timer is None or self._project is None or self.chart is None:
            return
        progress = self.project_page.chart_view.progress
        try:
            self._session_timer.start(
                self._project.id,
                None if progress is None else progress.done_by_color(),
            )
        except sqlite3.Error:
            return
        self._session_save_timer.start()
        self._session_refresh_timer.start()
        self._show_session()

    def _show_session(self) -> None:
        """Show the current session in the footer."""
        timer = self._session_timer
        if timer is None or timer.current is None:
            self.project_page.show_session(None)
            return
        self.project_page.show_session(
            timer.current.running, timer.duration(), timer.current.stitches
        )

    def _toggle_pause(self) -> None:
        """Pause the session, or resume it when it is already paused."""
        if self._session_timer is None or self._session_timer.current is None:
            return
        with suppress(sqlite3.Error):
            if self._session_timer.current.running:
                self._session_timer.pause()
            else:
                self._session_timer.resume()
        self._show_session()

    def _resume_session(self) -> None:
        """Resume a paused session when a stitch is marked."""
        if self._session_timer is None:
            return
        with suppress(sqlite3.Error):
            self._session_timer.resume()
        self._show_session()

    def _count_stitches(self) -> None:
        """Count in the session the stitches just marked or unmarked."""
        progress = self.project_page.chart_view.progress
        if self._session_timer is None or progress is None:
            return
        with suppress(sqlite3.Error):
            self._session_timer.count(progress.done_by_color())
        self._show_session()

    def _save_session(self) -> None:
        """Save the time so far; a failure is tried again a minute later."""
        if self._session_timer is None:
            return
        with suppress(sqlite3.Error):
            self._session_timer.save()

    def _end_session(self) -> None:
        """End the session of the project being left, if there is one."""
        self._session_save_timer.stop()
        self._session_refresh_timer.stop()
        if self._session_timer is None:
            return
        with suppress(sqlite3.Error):
            self._session_timer.end()
        self._show_session()

    def _view_changed(self) -> None:
        """Save the view soon, once the zoom or scrolling settles."""
        if self._view_loading or self._view_keeper is None or self._project is None:
            return
        self._view_save_timer.start()

    def _save_view(self) -> None:
        """Save where the person is in the chart; a failure is not shown."""
        self._view_save_timer.stop()
        if (
            self._view_keeper is None
            or self._project is None
            or self.project_page.chart_view.chart is None
        ):
            return
        try:
            self._view_keeper.save(self._project.id, self.project_page.view_state())
        except sqlite3.Error:
            return

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        """Save the view and end the session before the window closes.

        Args:
            event: The close event.
        """
        if self._view_save_timer.isActive():
            self._save_view()
        self._end_session()
        super().closeEvent(event)

    def _is_complete(self) -> bool:
        """Whether every stitch of the open chart is done."""
        progress = self.project_page.chart_view.progress
        if progress is None:
            return False
        total = progress.count_all()
        return total.total > 0 and total.done == total.total

    def _check_completion(self) -> None:
        """Announce a chart that has just been finished."""
        was_complete, self._complete = self._complete, self._is_complete()
        if self._complete and not was_complete:
            QTimer.singleShot(0, self._announce_completion)

    def _announce_completion(self) -> None:
        """Congratulate the person and offer to go back to Projetos."""
        if QApplication.mouseButtons() & Qt.MouseButton.LeftButton:
            # A dialog in the middle of a drag would swallow its release.
            QTimer.singleShot(100, self._announce_completion)
            return
        progress = self.project_page.chart_view.progress
        if progress is None or not self._is_complete():
            return
        if self._current != Screen.PROJECT:
            return
        name = self.project_page.title_label.text()
        leave = self.project_page.ask_leave_completed(name, progress.count_all().total)
        then = self._back_to_projects if leave else None
        asked = (
            self.spent_presenter is not None
            and self._project is not None
            and self.spent_presenter.open(self._project.id, then, only_unanswered=True)
        )
        if not asked and leave:
            self._back_to_projects()

    def _save_progress(self) -> None:
        """Save the stitches just marked, and tell when."""
        progress = self.project_page.chart_view.progress
        if self._progress_keeper is None or self._project is None or progress is None:
            return
        try:
            saved_at = self._progress_keeper.save(self._project.id, progress)
        except sqlite3.Error:
            saved_at = None
        self.project_page.show_saved(saved_at)

    def _show_details(self) -> None:
        """Fill the last import step with a name and the folders to choose.

        Coming back to the step keeps what the person had already chosen.
        """
        wizard = self.import_wizard
        name = self.imported_path.stem if self.imported_path is not None else ""
        folder_id, setup = None, None
        if self._details_filled:
            name, folder_id = wizard.project_name, wizard.project_folder_id
            setup = wizard.fabric_chooser.setup()
        wizard.show_project_details(
            name,
            self._folder_choices(),
            folder_id,
            setup or self._default_fabric_setup(),
        )
        self._details_filled = True
        grid, colors = self._read_grid, self.color_list
        chart = (
            None
            if grid is None or colors is None
            else StitchChart.from_color_list(grid, colors)
        )
        self.import_wizard.details_preview.set_preview(
            None if chart is None else ChartPreview(chart)
        )
        self._import_stitches = () if chart is None else stitches_left(chart)
        if self._spent_skeins is not None:
            self._import_factor = self._spent_skeins.adjustment()
        self._show_estimate()

    def _show_estimate(self) -> None:
        """Tell how many skeins the project uses with the fabric chosen."""
        setup = self.import_wizard.fabric_chooser.setup()
        if setup is None:
            # While the strands typed are wrong, the last estimate stays.
            return
        need = skein_need(self._import_stitches, setup, self._import_factor)
        self.import_wizard.show_estimate(need.total)

    def _folder_choices(self) -> list[tuple[int | None, str]]:
        folders: list[tuple[int | None, str]] = [(None, "Sem pasta")]
        if self._folders is not None:
            folders = [
                (count.folder.id, count.folder.name)
                for count in self._folders.overview().folders
            ] + folders
        return folders

    def _folder_name_dialog(self) -> str | None:
        dialog = FolderNameDialog(self)
        accepted = dialog.exec() == QDialog.DialogCode.Accepted
        name = dialog.name
        dialog.deleteLater()
        return name if accepted else None

    def _new_folder_in_import(self) -> None:
        """Create a folder without leaving the import, and choose it."""
        if self._folders is None:
            return
        name = self._ask_folder_name()
        if name is None:
            return
        try:
            folder = self._folders.create(name)
        except InvalidFolderNameError:
            return
        except DuplicateFolderNameError:
            # The folder the person wants already exists: choose it.
            folder = next(
                count.folder
                for count in self._folders.overview().folders
                if same_folder_name(count.folder.name, name)
            )
        self.import_wizard.show_folders(self._folder_choices(), folder.id)
        if self._projects_presenter is not None:
            self._projects_presenter.refresh()

    def _create_project(self) -> None:
        """Create the project with the chart the person confirmed."""
        grid, colors = self._read_grid, self.color_list
        if self._project_creator is None or grid is None or colors is None:
            self.show_screen(Screen.PROJECT)
            return
        wizard = self.import_wizard
        chart = StitchChart.from_color_list(grid, colors)
        try:
            project = self._project_creator.run(
                wizard.project_name,
                wizard.project_folder_id,
                self.imported_path,
                chart,
                wizard.fabric_chooser.setup(),
            )
        except InvalidProjectNameError:
            return
        except (OSError, sqlite3.Error):
            # The import stays open, so nothing confirmed is lost.
            QMessageBox.warning(self, PROJECT_NOT_SAVED, PROJECT_NOT_SAVED_FIX)
            return
        self._project = project
        self.chart = chart
        self.project_page.show_project(project.name, project.designer)
        if self._projects_presenter is not None:
            self._projects_presenter.refresh()
        self.show_screen(Screen.PROJECT)
        self.project_page.show_chart(chart)
        self._complete = self._is_complete()
        self._start_session()

    def _edit_credit(self) -> None:
        if self._projects is None or self._project is None:
            return
        dialog = CreditDialog(self._project.designer, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        credit = dialog.credit()
        self._project = self._projects.set_designer(
            self._project.id, credit.name, credit.source
        )
        self.project_page.show_project(self._project.name, self._project.designer)

    def _back_to_projects(self) -> None:
        self._end_session()
        if self._view_save_timer.isActive():
            self._save_view()
        if self._projects_presenter is not None:
            self._projects_presenter.refresh()
        self.show_screen(Screen.PROJECTS)

    def _open_import(self) -> None:
        if self._chart_importer is None:
            self.import_wizard.restart()
            self.show_screen(Screen.IMPORT)
            return
        path = self._choose_file()
        if path is None:
            return
        self._import_file(path)

    def _import_file(self, path: Path) -> None:
        if self._chart_importer is None:
            return
        try:
            chart = self._run_import(self._chart_importer, path)
        except UnsupportedFormatError:
            self._show_import_error(
                path,
                "Este tipo de arquivo não é aceito",
                "O TramaTrack importa gráficos em PDF, PNG ou JPG.",
                "salve ou exporte o gráfico em um desses formatos e importe "
                "o arquivo novo.",
            )
        except ChartFileError:
            self._show_import_error(
                path,
                "Não consegui abrir este arquivo",
                "O arquivo pode estar danificado, protegido por senha ou não "
                "ser do tipo que o nome indica.",
                "abra o arquivo em outro programa para conferir. Se abrir, "
                "salve uma cópia nova em PDF, PNG ou JPG e importe a cópia.",
            )
        else:
            self.imported_chart = chart
            self.imported_path = path
            hint = chart.size_hint
            self._typed_size = (hint.cols, hint.rows) if hint else None
            with wait_cursor():
                self.grid = self._with_hint_size(self._detect_grid(chart), chart)
            self.color_reading = None
            self.color_list = None
            self._colors_before = None
            self._read_grid = None
            self._details_filled = False
            self.import_wizard.restart()
            self.import_wizard.show_grid_preview(
                chart, self.grid, chart.size_hint, has_guess=self._guess is not None
            )
            self.show_screen(Screen.IMPORT)

    @staticmethod
    def _with_hint_size(grid: Grid | None, chart: ChartImage) -> Grid | None:
        """Start from the size the file states, which the person may change."""
        hint = chart.size_hint
        if grid is None or hint is None or hint.cols * hint.rows < 1:
            return grid
        return grid.with_size(hint.cols, hint.rows)

    def _change_grid_size(self, cols: int, rows: int) -> None:
        """Apply the size the person typed, which always wins (RF07, RF58)."""
        chart = self.imported_chart
        if chart is None:
            return
        self._typed_size = (cols, rows)
        if self.grid is None:
            return
        self.grid = self.grid.with_size(cols, rows)
        self.import_wizard.show_grid_preview(chart, self.grid, chart.size_hint)

    def _run_import(self, importer: ImportChart, path: Path) -> ChartImage:
        try:
            # The cursor is back to normal before any question below.
            with wait_cursor():
                return importer.run(path)
        except PagesNotJoinedError as error:
            if self._ask_first_page(path):
                return error.first_page
            raise

    def _ask_first_page_box(self, path: Path) -> bool:
        answer = QMessageBox.question(
            self,
            "Não consegui juntar as páginas",
            f"As páginas de {path.name} não se encaixam pela sobreposição, "
            "então não consegui montar um gráfico só.\n\n"
            "Importar só a primeira página do gráfico?",
        )
        return answer == QMessageBox.StandardButton.Yes

    def _detect_grid(self, chart: ChartImage) -> Grid | None:
        self._guess = None
        if self._grid_detector is None:
            return None
        try:
            return self._grid_detector.run(chart).grid
        except GridNotFoundError as error:
            # A doubtful grid is never taken as found, but it is a better
            # place to start adjusting by hand than an empty frame.
            self._guess = self._with_hint_size(error.guess, chart)
            return None

    def _show_import_error(self, path: Path, title: str, why: str, fix: str) -> None:
        self.import_wizard.show_file_error(title, path.name, why, fix)
        self.show_screen(Screen.IMPORT)

    def _first_grid(self, chart: ChartImage) -> Grid:
        if self.grid is not None:
            return self.grid
        if self._guess is not None:
            if self._typed_size is not None:
                return self._guess.with_size(*self._typed_size)
            return self._guess
        mx, my = chart.width * 0.05, chart.height * 0.05
        right, bottom = chart.width - mx, chart.height - my
        cols, rows = self._typed_size or (10, 10)
        return Grid(cols, rows, (mx, my), (right, my), (right, bottom), (mx, bottom))

    def _ask_calibration(self, chart: ChartImage, grid: Grid) -> Grid | None:
        dialog = GridCalibrationDialog(chart, grid, self)
        if dialog.exec() == GridCalibrationDialog.DialogCode.Accepted:
            return dialog.result_grid
        return None

    def _calibrate_grid(self) -> None:
        if self.imported_chart is None:
            return
        result = self._calibrate(
            self.imported_chart, self._first_grid(self.imported_chart)
        )
        if result is not None:
            self.grid = result
            self.import_wizard.show_grid_preview(
                self.imported_chart, result, self.imported_chart.size_hint
            )

    def _identify_colors(self) -> None:
        chart, grid = self.imported_chart, self.grid
        if self._color_identifier is None or chart is None or grid is None:
            return
        if self.color_reading is None or grid != self._read_grid:
            sensitivity = Sensitivity(self.import_wizard.color_step.sensitivity)
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                self.color_reading = self._color_identifier.run(
                    chart, grid, sensitivity
                )
            finally:
                QApplication.restoreOverrideCursor()
            self._read_grid = grid
            self.color_list = self._new_color_list()
            self._colors_before = None
        self._show_colors()

    def _new_color_list(self) -> ColorList:
        """Start the color list, with the legend of the file filling the lines."""
        assert self.color_reading is not None
        legend = self.imported_chart.legend if self.imported_chart else ()
        colors = ColorList.of(
            self.color_reading.colors,
            legend,
            self.color_reading.sensitivity.tolerance,
        )
        catalog = self._thread_catalog
        if catalog is None:
            return colors
        self.import_wizard.color_step.set_equivalents(
            catalog.equivalents(self._equivalent_brand())
        )
        return colors.with_threads(catalog.threads(), catalog.all_threads())

    def _regroup_colors(self, level: int) -> None:
        if self._color_identifier is None or self.color_reading is None:
            return
        regrouped = self._color_identifier.regroup(
            self.color_reading, Sensitivity(level)
        )
        if regrouped is self.color_reading:
            return
        self.color_reading = regrouped
        colors = self._new_color_list()
        if self.color_list is not None:
            colors = carry_choices(self.color_list, colors)
        self.color_list = colors
        # The notice of an earlier merge would bring the old colors back.
        self._colors_before = None
        self.import_wizard.color_step.toast.hide()
        self._show_colors()

    def _show_colors(self) -> None:
        if self.color_reading is not None and self.color_list is not None:
            self.import_wizard.show_colors(
                self.color_list,
                self.color_reading.sensitivity,
                self.color_reading.exact,
            )

    def _merge_colors(self, rows: list[int]) -> None:
        if self.color_list is None:
            return
        before = self.color_list
        try:
            after = before.merge(rows)
        except InvalidMergeError:
            return
        threads = before.differing_threads(rows)
        if threads:
            kept = before.groups[min(rows)]
            if not self.import_wizard.confirm_mixed_merge(
                threads, kept.name, f"{kept.brand} {kept.code}" if kept.code else ""
            ):
                return
        names = [f"“{before.groups[row].name}”" for row in sorted(rows)]
        joined = ", ".join(names[:-1]) + f" e {names[-1]}"
        self._apply_colors(before, after, f"{joined} viraram uma cor só.")

    def _split_color(self, row: int) -> None:
        if self.color_list is None:
            return
        before = self.color_list
        try:
            after = before.split(row)
        except InvalidMergeError:
            return
        group = before.groups[row]
        text = f"“{group.name}” foi separada em {len(group.parts)} cores."
        self._apply_colors(before, after, text)

    def _apply_colors(self, before: ColorList, after: ColorList, text: str) -> None:
        self._colors_before = before
        self.color_list = after
        self._show_colors()
        self.import_wizard.color_step.show_notice(text)

    def _rename_color(self, row: int, name: str) -> None:
        if self.color_list is None:
            return
        self.color_list = self.color_list.rename(row, name)
        self.import_wizard.color_step.keep_colors(self.color_list)

    def _mark_fabric(self, row: int, fabric: bool) -> None:
        if self.color_list is None:
            return
        self.color_list = self.color_list.set_fabric(row, fabric)
        self.import_wizard.color_step.keep_colors(self.color_list)

    def _change_symbol(self, row: int, symbol: str) -> None:
        if self.color_list is None:
            return
        try:
            self.color_list = self.color_list.set_symbol(row, symbol)
        except ValueError:
            return
        self.import_wizard.color_step.keep_colors(self.color_list)

    def _pick_import_thread(self, row: int) -> None:
        if self.color_list is None:
            return
        group = self.color_list.groups[row]
        self._open_thread_picker(
            group.rgb,
            group.brand,
            group.code,
            lambda thread: self._set_import_thread(row, thread),
        )

    def _set_import_thread(self, row: int, thread: Thread | None) -> None:
        if self.color_list is None:
            return
        self.color_list = self.color_list.set_thread(row, thread)
        # The notice of an earlier merge would undo this choice too.
        self._colors_before = None
        self.import_wizard.color_step.toast.hide()
        self.import_wizard.color_step.keep_colors(self.color_list)

    def _pick_project_thread(self, index: int) -> None:
        chart = self.project_page.chart_view.chart
        if chart is None:
            return
        color = chart.colors[index]
        self._open_thread_picker(
            color.rgb,
            color.brand,
            color.code,
            lambda thread: self._set_project_thread(index, thread),
        )

    def _set_project_thread(self, index: int, thread: Thread | None) -> None:
        if self._thread_changer is None or self._project is None:
            return
        try:
            chart = self._thread_changer.run(self._project.id, index, thread)
        except sqlite3.Error:
            self.project_page.show_saved(None)
            return
        if chart is None:
            return
        self.chart = chart
        self.project_page.show_thread(chart, index)
        self.project_page.show_saved(datetime.now(UTC))

    def _open_thread_picker(
        self,
        rgb: Rgb,
        brand: str,
        code: str,
        on_chosen: Callable[[Thread | None], None],
    ) -> None:
        """Open the window with the threads nearest to a color first."""
        catalog = self._thread_catalog
        if catalog is None:
            return
        picker = ThreadPicker(
            lambda text: catalog.nearest(rgb, text, brand),
            find_thread(catalog.all_threads(), brand, code),
            self,
        )
        picker.setStyleSheet(self.styleSheet())
        picker.chosen.connect(on_chosen)
        picker.finished.connect(picker.deleteLater)
        self.thread_picker = picker
        picker.open()

    def _review_doubts(self) -> None:
        chart, grid, colors = self.imported_chart, self._read_grid, self.color_list
        if chart is None or grid is None or colors is None:
            return
        dialog = DoubtReviewDialog(
            chart, grid, colors, self, symbols=self._swatch_symbols()
        )
        dialog.setStyleSheet(self.styleSheet())
        dialog.cell_confirmed.connect(self._choose_cell_color)
        dialog.all_accepted.connect(self._accept_all_doubts)
        dialog.finished.connect(self._review_closed)
        self.doubt_dialog = dialog
        dialog.open()

    def _review_closed(self) -> None:
        if self.doubt_dialog is not None:
            self.doubt_dialog.deleteLater()
            self.doubt_dialog = None

    def _choose_cell_color(self, row: int, col: int, index: int) -> None:
        if self.color_list is None:
            return
        self.color_list = self.color_list.choose(row, col, index)
        # The notice of an earlier merge would undo this choice too.
        self._colors_before = None
        self.import_wizard.color_step.toast.hide()
        self._show_colors()
        if self.doubt_dialog is not None:
            self.doubt_dialog.show_colors(self.color_list)

    def _accept_all_doubts(self) -> None:
        if self.color_list is None:
            return
        self.color_list = self.color_list.accept_doubts()
        self._colors_before = None
        self.import_wizard.color_step.toast.hide()
        self._show_colors()
        if self.doubt_dialog is not None:
            self.doubt_dialog.show_colors(self.color_list)

    def _undo_colors(self) -> None:
        if self._colors_before is None:
            return
        self.color_list, self._colors_before = self._colors_before, None
        self._show_colors()

    def _ask_for_file(self) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(
            self,
            "Escolher gráfico",
            "",
            "Gráficos (*.pdf *.png *.jpg *.jpeg);;Todos os arquivos (*)",
        )
        return Path(name) if name else None

    def _open_threads_from_project(self) -> None:
        self.show_screen(Screen.THREADS)
        self.threads_page.set_back(self.project_page.title_label.text())

    def _open_spent(self, project_id: int) -> None:
        """Show the skeins spent of a project."""
        if self.spent_presenter is not None:
            self.spent_presenter.open(project_id)

    def _open_project_spent(self) -> None:
        if self._project is not None:
            self._open_spent(self._project.id)

    def _connect(self) -> None:
        self.sidebar.area_selected.connect(self._open_area)
        self.settings_page.text_size_chosen.connect(self._change_text_size)
        self.settings_page.main_brand_chosen.connect(self._change_main_brand)
        self.settings_page.equivalent_brand_chosen.connect(
            self._change_equivalent_brand
        )
        self.settings_page.swatch_symbols_chosen.connect(self._change_swatch_symbols)
        self.settings_page.fabric_setup_chosen.connect(
            self._change_default_fabric_setup
        )
        self.help_page.welcome_requested.connect(self.show_welcome)
        self.gallery_page.projects_requested.connect(
            lambda: self._open_area(Screen.PROJECTS)
        )
        self.trash_page.projects_requested.connect(
            lambda: self._open_area(Screen.PROJECTS)
        )
        self.projects_page.choose_file_button.clicked.connect(self._open_import)
        self.projects_page.import_button.clicked.connect(self._open_import)
        # After the drop ends, so that a question does not hold the other app.
        self.projects_page.drop_area.file_dropped.connect(
            self._import_file, Qt.ConnectionType.QueuedConnection
        )
        self.import_wizard.closed.connect(self._back_to_projects)
        self.import_wizard.choose_another.connect(self._open_import)
        self.import_wizard.calibrate_requested.connect(self._calibrate_grid)
        self.import_wizard.grid_size_changed.connect(self._change_grid_size)
        self.import_wizard.grid_confirmed.connect(self._identify_colors)
        self.import_wizard.sensitivity_changed.connect(self._regroup_colors)
        self.import_wizard.merge_requested.connect(self._merge_colors)
        self.import_wizard.split_requested.connect(self._split_color)
        self.import_wizard.rename_requested.connect(self._rename_color)
        self.import_wizard.fabric_requested.connect(self._mark_fabric)
        self.import_wizard.symbol_requested.connect(self._change_symbol)
        self.import_wizard.colors_undo_requested.connect(self._undo_colors)
        self.import_wizard.review_requested.connect(self._review_doubts)
        self.import_wizard.line_requested.connect(self._pick_import_thread)
        self.project_page.color_cards.line_requested.connect(self._pick_project_thread)
        self.import_wizard.details_requested.connect(self._show_details)
        self.import_wizard.fabric_chooser.changed.connect(self._show_estimate)
        self.import_wizard.new_folder_requested.connect(self._new_folder_in_import)
        self.import_wizard.finished.connect(self._create_project)
        self.project_page.projects_button.clicked.connect(self._back_to_projects)
        self.project_page.chart_view.marked.connect(self._save_progress)
        self.project_page.chart_view.marked.connect(self._resume_session)
        self.project_page.chart_view.marked.connect(self._count_stitches)
        self.project_page.chart_view.marked.connect(self._check_completion)
        self.project_page.pause_button.clicked.connect(self._toggle_pause)
        self.project_page.chart_view.view_changed.connect(self._view_changed)
        self.project_page.credit_button.clicked.connect(self._edit_credit)
        self.project_page.history_button.clicked.connect(self._open_history)
        self.project_page.spent_button.clicked.connect(self._open_project_spent)
        self.projects_page.spent_requested.connect(self._open_spent)
        self.project_page.threads_button.clicked.connect(
            self._open_threads_from_project
        )
        self.history_page.back_button.clicked.connect(
            lambda: self.show_screen(Screen.PROJECT)
        )
        self.threads_page.back_button.clicked.connect(
            lambda: self.show_screen(Screen.PROJECT)
        )
