import json
import zipfile
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, QSize, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tramatrack.application.backup import ManageBackups
from tramatrack.application.folders import ManageFolders
from tramatrack.application.photos import ManagePhotos
from tramatrack.application.ports import InvalidBackupError
from tramatrack.application.projects import ManageProjects, ProjectInTrashError
from tramatrack.infrastructure.data_folder import DataFolder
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
from tramatrack.infrastructure.sqlite_spent_repository import SqliteSpentRepository
from tramatrack.infrastructure.sqlite_stash_repository import SqliteStashRepository
from tramatrack.infrastructure.sqlite_view_state_repository import (
    SqliteViewStateRepository,
)
from tramatrack.infrastructure.zip_backup_archive import ZipBackupArchive
from tramatrack.ui.gallery_page import load_picture
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen

START = datetime(2026, 12, 24, 15, 0, tzinfo=UTC)


class App:
    def __init__(self, root: Path, database: Database) -> None:
        self.folder = DataFolder(root)
        repository = self.repository = SqliteProjectRepository(database)
        files = ProjectChartFiles(self.folder)
        records = self.records = SqlitePhotoRepository(database)
        photo_files = self.photo_files = ProjectPhotoFiles(self.folder)
        self.now = START
        self.projects = ManageProjects(
            repository,
            files,
            lambda: self.now,
            photos=records,
            photo_files=photo_files,
        )
        folders = SqliteFolderRepository(database)
        self.folders = ManageFolders(folders, repository)
        self.photos = ManagePhotos(repository, records, photo_files, self._tick)
        self.backups = ManageBackups(
            repository,
            folders,
            SqliteChartRepository(database),
            SqliteProgressRepository(database),
            SqliteSessionRepository(database),
            SqliteViewStateRepository(database),
            SqliteStashRepository(database),
            SqliteSpentRepository(database),
            files,
            records,
            photo_files,
            SqliteBackupStore(database),
            ZipBackupArchive(),
            lambda: self.now,
        )

    def _tick(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now

    def window(self, chosen: Sequence[Path] = ()) -> MainWindow:
        return MainWindow(
            self.projects,
            self.folders,
            photos=self.photos,
            choose_photos=lambda: list(chosen),
        )

    def stored(self) -> list[str]:
        return sorted(
            p.relative_to(self.folder.root).as_posix()
            for p in self.folder.root.glob("fotos/*/*")
        )


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    with Database.open(tmp_path / "one" / "t.db") as database:
        yield App(tmp_path / "one", database)


@pytest.fixture
def other(tmp_path: Path) -> Iterator[App]:
    with Database.open(tmp_path / "two" / "t.db") as database:
        yield App(tmp_path / "two", database)


def picture(path: Path, size: tuple[int, int] = (40, 30), **save: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 40, 40)).save(path, **save)  # type: ignore[arg-type]
    return path


def test_photos_are_copied_and_survive_the_original(app: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    original = picture(tmp_path / "foto.jpg")

    added = app.photos.add(cat, [original, original])
    original.unlink()

    assert not added.failed
    assert app.stored() == [f"fotos/{cat}/foto (2).jpg", f"fotos/{cat}/foto.jpg"]
    assert all(item.path.is_file() for item in app.photos.gallery())


def test_only_jpg_and_png_images_are_taken(app: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    good = picture(tmp_path / "a.PNG")
    text = tmp_path / "b.jpg"
    text.write_bytes(b"not an image")
    gif = picture(tmp_path / "c.png", format="GIF")
    other_name = picture(tmp_path / "d.bmp")

    added = app.photos.add(cat, [good, text, gif, other_name, tmp_path / "no.png"])

    assert [photo.name for photo in added.photos] == ["a.PNG"]
    assert added.failed == ("b.jpg", "c.png", "d.bmp", "no.png")
    assert app.stored() == [f"fotos/{cat}/a.PNG"]


def test_gallery_is_newest_first_and_filtered(app: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    flowers = app.projects.create("Flores").id
    app.photos.add(cat, [picture(tmp_path / "1.png")])
    app.photos.add(flowers, [picture(tmp_path / "2.png")])
    app.photos.add(cat, [picture(tmp_path / "3.png")])

    assert [i.photo.name for i in app.photos.gallery()] == ["3.png", "2.png", "1.png"]
    assert [i.project_name for i in app.photos.gallery({cat})] == ["Gato", "Gato"]


def test_remove_deletes_the_copy_only(app: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    original = picture(tmp_path / "1.png")
    photo = app.photos.add(cat, [original]).photos[0]

    app.photos.remove(photo.id)
    app.photos.remove(photo.id)

    assert app.photos.gallery() == []
    assert app.stored() == []
    assert original.is_file()


def test_trash_hides_photos_until_restore_or_final_delete(
    app: App, tmp_path: Path
) -> None:
    cat = app.projects.create("Gato").id
    app.photos.add(cat, [picture(tmp_path / "1.png")])

    app.projects.delete(cat)
    assert app.photos.gallery() == []
    assert app.projects.list_trash()[0].photos == 1
    with pytest.raises(ProjectInTrashError):
        app.photos.add(cat, [tmp_path / "1.png"])

    app.projects.restore(cat)
    assert len(app.photos.gallery()) == 1

    app.projects.delete(cat)
    app.projects.delete_forever(cat)
    assert app.records.all() == []
    assert app.stored() == []


def test_a_duplicate_has_no_photos(app: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    app.photos.add(cat, [picture(tmp_path / "1.png")])

    copy = app.projects.duplicate(cat)

    assert app.records.of_project(copy.id) == []
    assert app.stored() == [f"fotos/{cat}/1.png"]


def test_backup_brings_the_photos_back(app: App, other: App, tmp_path: Path) -> None:
    cat = app.projects.create("Gato").id
    original = picture(tmp_path / "1.png")
    added = app.photos.add(cat, [original]).photos[0]
    backup = tmp_path / "b.zip"

    app.backups.export_all(backup)
    assert other.backups.import_backup(backup) == 1

    with zipfile.ZipFile(backup) as archive:
        assert json.loads(archive.read("backup.json"))["version"] == 4
    restored = other.photos.gallery()[0]
    assert restored.photo.added_at == added.added_at
    assert restored.path.read_bytes() == original.read_bytes()
    assert restored.project_name == "Gato"


def test_a_backup_with_a_missing_photo_entry_adds_nothing(
    app: App, other: App, tmp_path: Path
) -> None:
    cat = app.projects.create("Gato").id
    app.photos.add(cat, [picture(tmp_path / "1.png")])
    backup, broken = tmp_path / "b.zip", tmp_path / "broken.zip"
    app.backups.export_all(backup)
    with zipfile.ZipFile(backup) as source, zipfile.ZipFile(broken, "w") as target:
        for entry in source.infolist():
            if "/fotos/" not in entry.filename:
                target.writestr(entry, source.read(entry))

    with pytest.raises(InvalidBackupError):
        other.backups.import_backup(broken)
    assert other.stored() == []


def test_menu_adds_photos_and_undo_takes_them_back(
    qapp: QApplication, app: App, tmp_path: Path
) -> None:
    app.projects.create("Gato")
    sources = [picture(tmp_path / "1.png"), picture(tmp_path / "2.png")]
    window = app.window(sources)
    card = window.projects_page.cards[0]

    actions = {a.text(): a for a in card.build_menu().actions()}
    actions["Adicionar fotos"].trigger()

    toast = window.projects_page.toast
    assert toast.message.text() == "2 fotos adicionadas a “Gato”."
    assert len(app.stored()) == 2
    toast.undo_requested.emit()
    assert app.stored() == []


def test_gallery_screen_filters_and_deletes(
    qapp: QApplication,
    app: App,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = app.window()
    page = window.gallery_page
    window.sidebar.buttons[Screen.GALLERY].click()
    assert window.current_screen is Screen.GALLERY
    assert not page.nothing.isHidden()

    cat = app.projects.create("Gato & Cia").id
    flowers = app.projects.create("Flores").id
    app.projects.create("Sem foto")
    app.photos.add(cat, [picture(tmp_path / "1.png"), picture(tmp_path / "2.png")])
    app.photos.add(flowers, [picture(tmp_path / "3.png")])
    window.sidebar.buttons[Screen.PROJECTS].click()
    window.sidebar.buttons[Screen.GALLERY].click()

    assert page.nothing.isHidden()
    assert [c.text() for c in page.checks.values()] == ["Flores", "Gato && Cia"]
    assert len(page.tiles) == 3
    page.checks[cat].setChecked(True)
    assert [t.project_name for t in page.tiles] == ["Gato & Cia", "Gato & Cia"]

    monkeypatch.setattr(page.viewer, "confirm_delete", lambda: True)
    page.tiles[0].click()
    page.viewer.delete_button.click()
    assert page.stack.currentWidget() is not page.viewer
    assert len(page.tiles) == 1
    assert page.checked_projects() == {cat}
    assert page.toast.message.text() == "Foto apagada."
    assert len(app.stored()) == 2


def wheel(spot: QPointF, angle: int) -> QWheelEvent:
    return QWheelEvent(
        spot,
        spot,
        QPoint(),
        QPoint(0, angle),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )


def test_large_photo_opens_in_the_page_and_asks_before_deleting(
    qapp: QApplication,
    app: App,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cat = app.projects.create("Gato").id
    app.photos.add(cat, [picture(tmp_path / "1.png", (900, 600))])
    window = app.window()
    page = window.gallery_page
    window.resize(1100, 800)
    window.show()
    window.sidebar.buttons[Screen.GALLERY].click()
    windows = len(qapp.topLevelWidgets())

    page.tiles[0].click()
    qapp.processEvents()
    assert page.stack.currentWidget() is page.viewer
    assert len(qapp.topLevelWidgets()) == windows
    view = page.viewer.view
    assert view.fitted
    assert view.picture.pixmap().width() == 900
    assert 900 * view.zoom > page.tiles[0].iconSize().width()

    fitted = view.zoom
    spot = QPointF(view.viewport().rect().center())
    QApplication.sendEvent(view.viewport(), wheel(spot, 360))
    assert view.zoom > fitted
    bar = view.horizontalScrollBar()
    before = bar.value()
    middle = spot.toPoint()
    right = Qt.MouseButton.RightButton
    QTest.mousePress(view.viewport(), right, pos=middle)
    QTest.mouseMove(view.viewport(), middle - QPoint(60, 0))
    QTest.mouseRelease(view.viewport(), right, pos=middle - QPoint(60, 0))
    assert bar.value() > before

    monkeypatch.setattr(page.viewer, "confirm_delete", lambda: False)
    page.viewer.delete_button.click()
    assert page.stack.currentWidget() is page.viewer
    assert len(app.stored()) == 1

    page.viewer.close_button.click()
    assert page.stack.currentWidget() is not page.viewer

    # A click on the photo keeps it; a click beside it closes it.
    page.tiles[0].click()
    qapp.processEvents()
    left = Qt.MouseButton.LeftButton
    area = view.viewport().rect()
    QTest.mouseClick(view.viewport(), left, pos=area.center())
    assert page.stack.currentWidget() is page.viewer
    on_photo = view.mapFromScene(view.picture.sceneBoundingRect()).boundingRect()
    beside = QPoint(2, area.center().y())
    if on_photo.contains(beside):
        beside = QPoint(area.center().x(), 2)
    assert not on_photo.contains(beside)
    QTest.mouseClick(view.viewport(), left, pos=beside)
    assert page.stack.currentWidget() is not page.viewer
    page.tiles[0].click()
    QTest.mouseClick(page.viewer, left, pos=QPoint(4, 4))
    assert page.stack.currentWidget() is not page.viewer

    # Opening again shows the whole photo.
    page.tiles[0].click()
    assert view.fitted
    page.viewer.close_button.click()

    # Coming back to the screen starts on the grid.
    page.tiles[0].click()
    window.sidebar.buttons[Screen.PROJECTS].click()
    window.sidebar.buttons[Screen.GALLERY].click()
    assert page.stack.currentWidget() is not page.viewer


def test_a_phone_photo_is_turned_upright(qapp: QApplication, tmp_path: Path) -> None:
    exif = Image.Exif()
    exif[0x0112] = 6  # Turned a quarter.
    photo = picture(tmp_path / "turned.jpg", (400, 200), exif=exif)

    loaded = load_picture(photo, QSize(100, 100))

    assert (loaded.width(), loaded.height()) == (50, 100)
