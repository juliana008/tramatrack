from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from synthetic.cases import CASES
from synthetic.files import save_image, save_vector_pdf
from synthetic.generator import ChartSpec, generate
from tramatrack.__main__ import main
from tramatrack.application.chart_import import (
    ChartImage,
    ChartKind,
    ImportChart,
    PagesNotJoinedError,
)
from tramatrack.application.charts import CreateProjectFromChart, OpenChart
from tramatrack.application.color_identification import IdentifyColors
from tramatrack.application.folders import ManageFolders
from tramatrack.application.grid_detection import (
    DetectGrid,
    GridDetection,
    GridNotFoundError,
)
from tramatrack.application.projects import ManageProjects
from tramatrack.application.thread_catalog import ManageThreadCatalog
from tramatrack.domain.colors import Sensitivity
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.grid import Grid
from tramatrack.domain.grid_size_hint import GridSizeHint
from tramatrack.domain.legend import color_distance
from tramatrack.domain.threads import Thread
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.image_reader import ImageChartReader
from tramatrack.infrastructure.opencv_color_reader import OpenCvColorReader
from tramatrack.infrastructure.opencv_grid_detector import OpenCvGridDetector
from tramatrack.infrastructure.pdf_reader import PdfChartReader
from tramatrack.infrastructure.project_files import ProjectChartFiles
from tramatrack.infrastructure.sqlite_chart_repository import SqliteChartRepository
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_folder_repository import SqliteFolderRepository
from tramatrack.infrastructure.sqlite_project_repository import (
    SqliteProjectRepository,
)
from tramatrack.ui.color_step import COL_LINE, COL_SPLIT, COL_SYMBOL, NO_LINE
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import NEW_FOLDER_ITEM, ImportWizard, Screen
from tramatrack.ui.welcome_dialog import WelcomeDialog


@pytest.fixture
def window(qapp: QApplication) -> Iterator[MainWindow]:
    main_window = MainWindow()
    yield main_window
    main_window.deleteLater()


def test_starts_on_projects(window: MainWindow) -> None:
    assert window.windowTitle() == "TramaTrack"
    assert window.current_screen is Screen.PROJECTS
    assert window.sidebar.buttons[Screen.PROJECTS].isChecked()


@pytest.mark.parametrize(
    "screen",
    [Screen.THREADS, Screen.TRASH, Screen.SETTINGS, Screen.HELP, Screen.PROJECTS],
)
def test_sidebar_opens_each_area(window: MainWindow, screen: Screen) -> None:
    window.show_screen(Screen.HISTORY)
    window.sidebar.buttons[screen].click()

    assert window.current_screen is screen
    assert window.sidebar.buttons[screen].isChecked()


def test_choose_file_opens_import_at_grid_step(window: MainWindow) -> None:
    window.projects_page.choose_file_button.click()

    assert window.current_screen is Screen.IMPORT
    assert window.import_wizard.step == 0


def test_import_steps_lead_to_project(window: MainWindow) -> None:
    wizard = window.import_wizard
    window.projects_page.choose_file_button.click()

    wizard.next_button.click()
    assert wizard.step == 1
    wizard.next_button.click()
    assert wizard.step == 2
    assert wizard.next_button.text() == "Criar projeto"
    assert not wizard.next_button.isEnabled()
    wizard.name_edit.setText("Enfeite")
    wizard.next_button.click()

    assert window.current_screen is Screen.PROJECT


def test_import_back_returns_to_previous_step_then_projects(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ImportWizard, "confirm_cancel", lambda self: True)
    wizard = window.import_wizard
    window.projects_page.choose_file_button.click()
    wizard.next_button.click()

    wizard.back_button.click()
    assert wizard.step == 0
    assert wizard.next_button.text() == "Continuar"
    wizard.back_button.click()

    assert window.current_screen is Screen.PROJECTS


def test_import_restarts_at_first_step(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ImportWizard, "confirm_cancel", lambda self: True)
    window.projects_page.choose_file_button.click()
    window.import_wizard.next_button.click()
    window.import_wizard.back_button.click()
    window.import_wizard.back_button.click()

    window.projects_page.choose_file_button.click()

    assert window.import_wizard.step == 0


def test_step_labels_mark_done_and_current(window: MainWindow) -> None:
    wizard = window.import_wizard
    window.projects_page.choose_file_button.click()
    wizard.next_button.click()

    texts = [label.text() for label in wizard.step_labels]
    current = [label.property("current") for label in wizard.step_labels]

    assert texts == ["✓ Arquivo", "✓ Grid", "3 Cores", "4 Projeto"]
    assert current == [False, False, True, False]


@pytest.mark.parametrize(
    ("leave", "expected"), [(True, Screen.PROJECTS), (False, Screen.IMPORT)]
)
def test_cancel_import_asks_first(
    window: MainWindow,
    monkeypatch: pytest.MonkeyPatch,
    leave: bool,
    expected: Screen,
) -> None:
    monkeypatch.setattr(ImportWizard, "confirm_cancel", lambda self: leave)
    window.projects_page.choose_file_button.click()

    window.import_wizard.cancel_button.click()

    assert window.current_screen is expected


@pytest.mark.parametrize(
    ("answer", "expected"), [("Sair", True), ("Continuar importando", False)]
)
def test_confirm_cancel_dialog(
    window: MainWindow, qapp: QApplication, answer: str, expected: bool
) -> None:
    seen: list[str] = []

    def click_answer() -> None:
        box = qapp.activeModalWidget()
        assert isinstance(box, QMessageBox)
        seen.append(box.text())
        next(b for b in box.buttons() if b.text() == answer).click()

    QTimer.singleShot(0, click_answer)

    assert window.import_wizard.confirm_cancel() is expected
    assert seen == ["Sair da importação?"]


def test_project_history_and_back(window: MainWindow) -> None:
    window.show_screen(Screen.PROJECT)

    window.project_page.history_button.click()
    assert window.current_screen is Screen.HISTORY
    window.history_page.back_button.click()

    assert window.current_screen is Screen.PROJECT


def test_threads_from_project_offer_way_back(window: MainWindow) -> None:
    window.show_screen(Screen.PROJECT)

    window.project_page.threads_button.click()
    assert window.current_screen is Screen.THREADS
    assert window.sidebar.buttons[Screen.THREADS].isChecked()
    assert not window.threads_page.back_button.isHidden()
    window.threads_page.back_button.click()

    assert window.current_screen is Screen.PROJECT


def test_threads_from_sidebar_hide_way_back(window: MainWindow) -> None:
    window.show_screen(Screen.PROJECT)
    window.project_page.threads_button.click()

    window.sidebar.buttons[Screen.PROJECTS].click()
    window.sidebar.buttons[Screen.THREADS].click()

    assert window.threads_page.back_button.isHidden()


def test_project_returns_to_projects(window: MainWindow) -> None:
    window.show_screen(Screen.PROJECT)

    window.project_page.projects_button.click()

    assert window.current_screen is Screen.PROJECTS


def test_main_opens_window_and_exits_with_app_code(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(DataFolder, "default", classmethod(lambda cls: cls(tmp_path)))
    monkeypatch.setattr(QApplication, "exec", lambda *args: 0)
    shown: list[WelcomeDialog] = []
    monkeypatch.setattr(WelcomeDialog, "exec", lambda dialog: shown.append(dialog) or 0)

    with pytest.raises(SystemExit) as exit_info:
        main()

    assert len(shown) == 1

    assert exit_info.value.code == 0
    windows = [w for w in qapp.topLevelWidgets() if isinstance(w, MainWindow)]
    assert any(w.isVisible() for w in windows)
    for w in windows:
        w.close()
        w.deleteLater()


def _window_with_importer(qapp: QApplication, chosen: list[Path | None]) -> MainWindow:
    return MainWindow(
        chart_importer=ImportChart([ImageChartReader(), PdfChartReader()]),
        choose_file=lambda: chosen.pop(0),
    )


def test_choosing_a_chart_opens_the_wizard(qapp: QApplication, tmp_path: Path) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = _window_with_importer(qapp, [chart])

    window.projects_page.choose_file_button.click()

    assert window.current_screen == Screen.IMPORT
    assert not window.import_wizard.showing_error
    assert window.imported_chart is not None
    assert window.imported_path == chart


def test_cancelling_the_file_dialog_stays_on_projects(qapp: QApplication) -> None:
    window = _window_with_importer(qapp, [None])

    window.projects_page.choose_file_button.click()

    assert window.current_screen == Screen.PROJECTS


def test_unreadable_file_shows_the_error_and_a_second_try_works(
    qapp: QApplication, tmp_path: Path
) -> None:
    broken = tmp_path / "enfeite.pdf"
    broken.write_bytes(b"not a pdf")
    good = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = _window_with_importer(qapp, [broken, good])

    window.projects_page.choose_file_button.click()

    wizard = window.import_wizard
    assert wizard.showing_error
    assert wizard.error_title.text() == "Não consegui abrir este arquivo"
    assert wizard.error_file.text() == "enfeite.pdf"
    assert wizard.step_labels[0].text() == "! Arquivo"
    wizard.choose_other_button.click()
    assert not wizard.showing_error
    assert window.imported_chart is not None


def test_unsupported_file_shows_its_own_error(
    qapp: QApplication, tmp_path: Path
) -> None:
    other = tmp_path / "grafico.bmp"
    other.write_bytes(b"x")
    window = _window_with_importer(qapp, [other])

    window.projects_page.choose_file_button.click()

    assert window.import_wizard.error_title.text() == (
        "Este tipo de arquivo não é aceito"
    )


def _detecting_window(
    qapp: QApplication, chart: Path, detector: DetectGrid
) -> MainWindow:
    return MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        grid_detector=detector,
    )


def test_grid_step_previews_the_detected_grid(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = _detecting_window(qapp, chart, DetectGrid(OpenCvGridDetector()))

    window.projects_page.choose_file_button.click()

    wizard = window.import_wizard
    assert window.grid is not None
    assert wizard.grid_preview.has_grid
    assert str(window.grid.cols) in wizard.grid_summary.text()
    assert wizard.next_button.isEnabled()


def test_grid_step_blocks_continuing_without_a_grid(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        calibrate=lambda c, g: Grid(
            5, 4, (1.0, 1.0), (40.0, 1.0), (40.0, 30.0), (1.0, 30.0)
        ),
        grid_detector=DetectGrid(_NoGrid()),
    )

    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    assert not wizard.grid_preview.has_grid
    assert not wizard.next_button.isEnabled()

    wizard.calibrate_button.click()

    assert wizard.grid_preview.has_grid
    assert "5 colunas por 4 linhas" in wizard.grid_summary.text()
    assert wizard.next_button.isEnabled()


_PLACED = Grid(5, 4, (1.0, 1.0), (40.0, 1.0), (40.0, 30.0), (1.0, 30.0))
_GUESS = Grid(9, 7, (3.0, 4.0), (50.0, 4.0), (50.0, 40.0), (3.0, 40.0))


class _DoubtfulGrid:
    def detect(self, chart: ChartImage) -> GridDetection:
        return GridDetection(_GUESS, 0.2)


def test_a_doubtful_grid_is_where_the_hand_adjustment_starts(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    seen: list[Grid] = []

    def calibrate(image: ChartImage, first: Grid) -> Grid | None:
        seen.append(first)
        return None

    window = MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        calibrate=calibrate,
        grid_detector=DetectGrid(_DoubtfulGrid()),
    )
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard

    assert window.grid is None
    assert not wizard.next_button.isEnabled()
    assert "não tenho certeza" in wizard.grid_summary.text()
    wizard.calibrate_button.click()
    assert seen == [_GUESS]


class _NoGrid:
    def detect(self, chart: ChartImage) -> GridDetection:
        raise GridNotFoundError


def _coloring_window(qapp: QApplication, chart: Path) -> MainWindow:
    return MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        grid_detector=DetectGrid(OpenCvGridDetector()),
        color_identifier=IdentifyColors(OpenCvColorReader()),
    )


def test_leaving_the_grid_step_shows_the_colors(
    qapp: QApplication, tmp_path: Path
) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard

    wizard.next_button.click()

    assert wizard.step == 1
    assert window.color_reading is not None
    assert wizard.color_step.table.rowCount() == 5
    assert wizard.color_step.summary.text() == "5 cores · 180 pontos"


class _Catalog(ManageThreadCatalog):
    def __init__(self) -> None:
        self._all = [
            Thread("Anchor", "00901", (250, 250, 250)),
            Thread("Anchor", "00902", (20, 20, 20)),
        ]

    def brands(self) -> list[str]:
        return ["Anchor", "DMC"]

    def main_brand(self) -> str:
        return "Anchor"

    def threads(self, brand: str = "") -> list[Thread]:
        return self._all if brand in ("", "Anchor") else []

    def all_threads(self) -> list[Thread]:
        return self._all

    def search(self, text: str) -> list[Thread]:
        return [thread for thread in self._all if text in thread.name]


def test_the_import_suggests_threads_that_can_be_changed(
    qapp: QApplication, tmp_path: Path
) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "grafico.png")
    window = MainWindow(
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        grid_detector=DetectGrid(OpenCvGridDetector()),
        color_identifier=IdentifyColors(OpenCvColorReader()),
        thread_catalog=_Catalog(),
    )
    window.projects_page.choose_file_button.click()
    window.import_wizard.next_button.click()
    assert window.color_list is not None
    assert all(group.suggested for group in window.color_list.groups)

    window.import_wizard.color_step.table.cellClicked.emit(0, COL_LINE)
    picker = window.thread_picker
    assert picker is not None
    picker.none_button.click()

    first = window.color_list.groups[0]
    assert (first.code, first.suggested) == ("", False)
    item = window.import_wizard.color_step.table.item(0, COL_LINE)
    assert item is not None and item.text() == NO_LINE


def test_the_slider_regroups_the_colors(qapp: QApplication, tmp_path: Path) -> None:
    case = next(case for case in CASES if case.name == "close_colors")
    chart = save_image(case.generate(), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()
    found = wizard.color_step.table.rowCount()

    wizard.color_step.slider.setValue(10)

    assert window.color_reading is not None
    assert window.color_reading.sensitivity == Sensitivity(10)
    assert wizard.color_step.table.rowCount() > found


def test_colors_are_read_again_only_for_another_grid(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()
    first = window.color_reading
    wizard.color_step.slider.setValue(7)
    regrouped = window.color_reading

    wizard.back_button.click()
    wizard.next_button.click()

    assert window.color_reading is regrouped
    assert regrouped is not first
    assert wizard.color_step.sensitivity == 7


def test_a_new_chart_starts_at_the_default_sensitivity(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    window.import_wizard.next_button.click()
    window.import_wizard.color_step.slider.setValue(9)

    window.projects_page.choose_file_button.click()

    assert window.color_reading is None
    assert window.import_wizard.color_step.sensitivity == Sensitivity().level
    assert window.import_wizard.color_step.table.rowCount() == 0


def test_merging_colors_can_be_undone_and_split(
    qapp: QApplication, tmp_path: Path
) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()
    step = wizard.color_step

    step._select_box(0).setChecked(True)
    step._select_box(1).setChecked(True)
    step.merge_button.click()

    assert step.table.rowCount() == 4
    assert step.summary.text() == "4 cores · 180 pontos"
    assert step.toast.message.text().endswith("viraram uma cor só.")

    step.toast.undo_button.click()
    assert step.table.rowCount() == 5

    step._select_box(0).setChecked(True)
    step._select_box(1).setChecked(True)
    step.merge_button.click()
    assert window.color_list is not None
    assert window.color_list.chart_colors.rows == 12
    holder = step.table.cellWidget(0, COL_SPLIT)
    assert holder is not None
    holder.findChild(QPushButton).click()  # type: ignore[union-attr]

    assert step.table.rowCount() == 5


def test_a_new_name_is_kept_until_the_sensitivity_changes(
    qapp: QApplication, tmp_path: Path
) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()

    wizard.color_step.rename_requested.emit(0, "Azul")
    assert window.color_list is not None
    assert window.color_list.groups[0].name == "Azul"

    wizard.back_button.click()
    wizard.next_button.click()
    assert window.color_list.groups[0].name == "Azul"
    assert window.color_list is not None


def test_a_new_symbol_is_kept_and_shown(qapp: QApplication, tmp_path: Path) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()

    wizard.color_step.symbol_requested.emit(0, "☂")
    assert window.color_list is not None
    assert window.color_list.groups[0].symbol == "☂"
    assert wizard.color_step.table.item(0, COL_SYMBOL).text() == "☂"  # type: ignore[union-attr]

    wizard.color_step.symbol_requested.emit(0, window.color_list.groups[1].symbol)
    assert window.color_list.groups[0].symbol == "☂"


def test_cells_in_doubt_can_be_checked_and_stay_so_with_the_sensitivity(
    qapp: QApplication, tmp_path: Path
) -> None:
    case = next(case for case in CASES if case.name == "watermark")
    chart = save_image(case.generate(), tmp_path / "grafico.png")
    window = _coloring_window(qapp, chart)
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard
    wizard.next_button.click()
    step = wizard.color_step
    assert window.color_list is not None
    doubts = window.color_list.doubtful_cells
    assert doubts
    assert not step.doubt_notice.isHidden()
    assert f"{len(doubts)} ponto" in step.doubt_text.text()

    before = [group.count for group in window.color_list.groups]

    step.review_button.click()
    dialog = window.doubt_dialog
    assert dialog is not None
    first = doubts[0]
    dialog.swatches[first.other].click()
    dialog.confirm_button.click()

    assert window.color_list.choices
    cell = window.color_list.doubtful_cells[0]
    assert cell.checked and cell.chosen == first.other
    counts = [group.count for group in window.color_list.groups]
    assert counts[first.other] == before[first.other] + 1
    assert counts[first.group] == before[first.group] - 1
    assert dialog.current == (1 if len(doubts) > 1 else -1)
    dialog.close_button.click()
    assert window.doubt_dialog is None

    checked = window.color_list.groups[cell.chosen].rgb
    step.slider.setValue(4)
    after = {(c.row, c.col): c for c in window.color_list.doubtful_cells}
    assert [place for place, c in after.items() if c.checked] == [(cell.row, cell.col)]
    kept = after[(cell.row, cell.col)]
    assert color_distance(window.color_list.groups[kept.chosen].rgb, checked) < 10

    # It can still be changed.
    step.review_button.click()
    dialog = window.doubt_dialog
    assert dialog is not None
    dialog.points.setCurrentRow(list(after).index((cell.row, cell.col)))
    assert dialog.tested() == kept.chosen
    dialog.close_button.click()


def test_a_vector_pdf_shows_its_exact_colors(
    qapp: QApplication, tmp_path: Path
) -> None:
    chart = generate(ChartSpec(rows=12, cols=15, colors=8, close_colors=True, seed=5))
    save_vector_pdf(chart, tmp_path / "grafico.pdf")
    window = MainWindow(
        chart_importer=ImportChart([PdfChartReader()]),
        choose_file=lambda: tmp_path / "grafico.pdf",
        calibrate=lambda c, g: g.with_size(16, 12),
        grid_detector=DetectGrid(OpenCvGridDetector()),
        color_identifier=IdentifyColors(OpenCvColorReader()),
    )
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard

    wizard.next_button.click()

    step = wizard.color_step
    used = len({int(index) for index in chart.cells.reshape(-1)})
    assert window.color_reading is not None and window.color_reading.exact
    assert step.table.rowCount() == used
    assert step.sensitivity_controls.isHidden()
    assert not step.exact_note.isHidden()

    wizard.back_button.click()
    wizard.calibrate_button.click()
    wizard.next_button.click()

    assert not window.color_reading.exact
    assert not step.sensitivity_controls.isHidden()
    assert step.exact_note.isHidden()


def test_pages_that_do_not_join_can_be_imported_as_the_first_page(
    qapp: QApplication, tmp_path: Path
) -> None:
    first = ChartImage(np.full((20, 20, 3), 255, np.uint8), ChartKind.VECTOR_PDF)

    class Importer:
        def run(self, path: Path) -> ChartImage:
            raise PagesNotJoinedError(first)

    asked: list[Path] = []

    def ask(path: Path) -> bool:
        asked.append(path)
        return True

    file = tmp_path / "a.pdf"
    main_window = MainWindow(
        chart_importer=Importer(),  # type: ignore[arg-type]
        choose_file=lambda: file,
        ask_first_page=ask,
    )
    main_window.projects_page.choose_file_button.click()

    assert asked == [file]
    assert main_window.imported_chart is first
    assert main_window.current_screen is Screen.IMPORT
    main_window.deleteLater()


class _HintedReader:
    def __init__(self, hint: GridSizeHint | None) -> None:
        self._hint = hint

    def can_read(self, path: Path) -> bool:
        return True

    def read(self, path: Path) -> ChartImage:
        pixels = np.full((60, 80, 3), 255, dtype=np.uint8)
        return ChartImage(pixels, ChartKind.VECTOR_PDF, size_hint=self._hint)


class _FixedGrid:
    def detect(self, chart: ChartImage) -> GridDetection:
        grid = Grid(10, 8, (1.0, 1.0), (70.0, 1.0), (70.0, 50.0), (1.0, 50.0))
        return GridDetection(grid, 1.0)


def _hinted_window(hint: GridSizeHint | None) -> MainWindow:
    return MainWindow(
        chart_importer=ImportChart([_HintedReader(hint)]),  # type: ignore[list-item]
        choose_file=lambda: Path("x.pdf"),
        grid_detector=DetectGrid(_FixedGrid()),
    )


def test_the_grid_size_of_the_file_fills_the_fields(qapp: QApplication) -> None:
    window = _hinted_window(GridSizeHint(48, 57, "Pattern size: 48 x 57"))

    window.projects_page.choose_file_button.click()

    wizard = window.import_wizard
    assert (wizard.cols_box.value(), wizard.rows_box.value()) == (48, 57)
    assert window.grid is not None
    assert (window.grid.cols, window.grid.rows) == (48, 57)
    assert "Igual ao que o arquivo informa" in wizard.size_message.text()
    assert "Pattern size: 48 x 57" in wizard.size_message.text()


def test_the_typed_size_wins_over_the_file(qapp: QApplication) -> None:
    window = _hinted_window(GridSizeHint(48, 57, "Pattern size: 48 x 57"))
    window.projects_page.choose_file_button.click()
    wizard = window.import_wizard

    wizard.cols_box.setValue(40)

    assert window.grid is not None
    assert (window.grid.cols, window.grid.rows) == (40, 57)
    assert "O arquivo informa 48 × 57. Com 40 × 57" in wizard.size_message.text()


def test_without_a_hint_the_detected_size_is_kept_and_no_message(
    qapp: QApplication,
) -> None:
    window = _hinted_window(None)

    window.projects_page.choose_file_button.click()

    wizard = window.import_wizard
    assert (wizard.cols_box.value(), wizard.rows_box.value()) == (10, 8)
    assert wizard.size_message.isHidden()


def test_the_hint_size_starts_the_manual_grid_when_none_is_found(
    qapp: QApplication,
) -> None:
    seen: list[Grid] = []

    def calibrate(chart: ChartImage, grid: Grid) -> Grid | None:
        seen.append(grid)
        return None

    window = MainWindow(
        chart_importer=ImportChart([_HintedReader(GridSizeHint(48, 57, "x"))]),  # type: ignore[list-item]
        choose_file=lambda: Path("x.pdf"),
        calibrate=calibrate,
        grid_detector=DetectGrid(_NoGrid()),
    )
    window.projects_page.choose_file_button.click()
    window.import_wizard.calibrate_button.click()

    assert (seen[0].cols, seen[0].rows) == (48, 57)


def _saving_window(
    qapp: QApplication, chart: Path, data: DataFolder
) -> tuple[MainWindow, Database]:
    database = Database.open(data.database_path)
    files = ProjectChartFiles(data)
    project_repository = SqliteProjectRepository(database)
    charts = SqliteChartRepository(database)
    projects = ManageProjects(project_repository, files)
    folders = ManageFolders(SqliteFolderRepository(database), project_repository)
    window = MainWindow(
        projects,
        folders,
        chart_importer=ImportChart([ImageChartReader()]),
        choose_file=lambda: chart,
        grid_detector=DetectGrid(OpenCvGridDetector()),
        color_identifier=IdentifyColors(OpenCvColorReader()),
        project_creator=CreateProjectFromChart(projects, folders, files, charts),
        chart_opener=OpenChart(charts),
    )
    return window, database


def test_creating_the_project_saves_the_chart_and_reopens_it(
    qapp: QApplication, tmp_path: Path
) -> None:
    spec = ChartSpec(rows=12, cols=15, colors=4, seed=3)
    chart = save_image(generate(spec), tmp_path / "meu grafico.png")
    data = DataFolder(tmp_path / "data")
    window, database = _saving_window(qapp, chart, data)
    with database:
        natal = ManageFolders(
            SqliteFolderRepository(database), SqliteProjectRepository(database)
        ).create("Natal")
        window.projects_page.choose_file_button.click()
        wizard = window.import_wizard
        wizard.next_button.click()
        wizard.next_button.click()

        assert wizard.step == 2
        assert wizard.name_edit.text() == "meu grafico"
        assert wizard.folder_box.itemText(wizard.folder_box.count() - 2) == "Sem pasta"
        assert wizard.folder_box.currentText() != NEW_FOLDER_ITEM
        wizard.name_edit.setText("Enfeite gótico")
        wizard.folder_box.setCurrentIndex(wizard.folder_box.findData(natal.id))
        assert wizard.fabric_chooser.setup() == FabricSetup(14, 2)
        wizard.fabric_chooser.count_buttons[16].click()
        wizard.fabric_chooser.strand_buttons[3].click()
        wizard.next_button.click()

        assert window.current_screen is Screen.PROJECT
        assert window.project_page.title_label.text() == "Enfeite gótico"
        assert window.chart is not None
        assert (window.chart.grid.cols, window.chart.grid.rows) == (15, 12)

        saved = window.chart
        window.chart = None
        window._open_project(window._project.id)  # type: ignore[union-attr]
        assert window.chart == saved
        assert window.project_page.chart_view.chart == saved
        assert window._project is not None
        assert window._project.fabric_setup == FabricSetup(16, 3)
        stored = data.project_chart_path(window._project.id)  # type: ignore[union-attr]
        assert (stored / "meu grafico.png").is_file()
    window.deleteLater()


def test_the_choices_go_through_the_sensitivity_to_the_saved_project(
    qapp: QApplication, tmp_path: Path
) -> None:
    case = next(case for case in CASES if case.name == "close_colors")
    chart = save_image(case.generate(), tmp_path / "grafico.png")
    window, database = _saving_window(qapp, chart, DataFolder(tmp_path / "data"))
    with database:
        window.projects_page.choose_file_button.click()
        wizard = window.import_wizard
        wizard.next_button.click()
        step = wizard.color_step
        step.slider.setValue(10)
        assert window.color_list is not None
        rows = step.table.rowCount()
        for row in range(rows):
            step.rename_requested.emit(row, f"Minha {row}")
        window._set_import_thread(1, Thread("Anchor", "46", (1, 2, 3)))
        step.symbol_requested.emit(1, "☂")
        step.fabric_requested.emit(0, True)
        step.merge_requested.emit([rows - 2, rows - 1])
        chosen = window.color_list.groups

        fewer = []
        for _ in range(9):
            step.fewer_button.click()
            fewer.append(step.table.rowCount())
        assert min(fewer) < len(chosen)
        assert all(group.renamed for group in window.color_list.groups)
        assert step.toast.isHidden()
        for _ in range(9):
            step.more_button.click()
        assert window.color_list.groups == chosen

        wizard.next_button.click()
        wizard.next_button.click()

        assert window._project is not None
        window.chart = None
        window._open_project(window._project.id)
        saved = window.chart
        assert saved is not None
        assert [color.name for color in saved.colors] == [g.name for g in chosen]
        assert saved.colors[0].fabric
        assert (saved.colors[1].code, saved.colors[1].symbol) == ("46", "☂")
    window.deleteLater()


def test_the_project_needs_a_name(qapp: QApplication, tmp_path: Path) -> None:
    chart = save_image(generate(ChartSpec(seed=1)), tmp_path / "grafico.png")
    window, database = _saving_window(qapp, chart, DataFolder(tmp_path / "data"))
    with database:
        window.projects_page.choose_file_button.click()
        wizard = window.import_wizard
        wizard.next_button.click()
        wizard.next_button.click()

        wizard.name_edit.setText("   ")

        assert not wizard.next_button.isEnabled()
        wizard.name_edit.setText("Rato")
        assert wizard.next_button.isEnabled()
    window.deleteLater()
