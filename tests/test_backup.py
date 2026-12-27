import json
import zipfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QApplication

from tramatrack.application.backup import ManageBackups
from tramatrack.application.folders import ManageFolders
from tramatrack.application.photos import ManagePhotos
from tramatrack.application.ports import (
    BackupFile,
    BackupTooNewError,
    InvalidBackupError,
)
from tramatrack.application.projects import ManageProjects, ProjectInTrashError
from tramatrack.domain.backup import (
    backup_file_name,
    imported_name,
    is_safe_file_name,
    safe_file_name,
)
from tramatrack.domain.colors import HalfStitch
from tramatrack.domain.grid import Grid
from tramatrack.domain.project import DesignerCredit, ProjectStatus
from tramatrack.domain.session import EmbroiderySession
from tramatrack.domain.stash import Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.view_state import ViewState
from tramatrack.infrastructure import zip_backup_archive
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
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.settings_page import COPYRIGHT_WARNING

NOW = datetime(2026, 12, 24, 15, 0, tzinfo=UTC)
OLD = NOW - timedelta(days=200)
CHART = StitchChart(
    Grid(3, 2, (0.5, 0), (30, 1), (30, 20), (0, 20)),
    (
        ChartColor("Vermelho", (179, 38, 46), "♥", "Anchor", "00046", suggested=True),
        ChartColor("Tecido", (255, 255, 255), "★", fabric=True),
    ),
    ((0, 0, 1), (1, 0, 0)),
    (HalfStitch(0, 2, 0),),
)
DONE = {(0, 1), (1, 2)}
SESSIONS = [
    EmbroiderySession(OLD, OLD + timedelta(hours=1), timedelta(minutes=42.5)),
    EmbroiderySession(NOW, NOW, timedelta(seconds=3), stitches={0: 2, 1: -1}),
]
VIEW = ViewState("symbols", False, 12.5, 1.25, 0.5, 0)


class App:
    """The use cases on a data folder of their own, like one computer."""

    def __init__(self, root: Path, database: Database) -> None:
        self.folder = DataFolder(root)
        self.repository = SqliteProjectRepository(database)
        self.charts = SqliteChartRepository(database)
        self.progress = SqliteProgressRepository(database)
        self.sessions = SqliteSessionRepository(database)
        self.views = SqliteViewStateRepository(database)
        folders = SqliteFolderRepository(database)
        self.stash = SqliteStashRepository(database)
        self.spent = SqliteSpentRepository(database)
        self.files = ProjectChartFiles(self.folder)
        self.photo_repository = SqlitePhotoRepository(database)
        self.photo_files = ProjectPhotoFiles(self.folder)
        self.projects = ManageProjects(
            self.repository,
            self.files,
            lambda: NOW,
            photos=self.photo_repository,
            photo_files=self.photo_files,
        )
        self.photos = ManagePhotos(
            self.repository, self.photo_repository, self.photo_files, lambda: NOW
        )
        self.folders = ManageFolders(folders, self.repository)
        self.store = SqliteBackupStore(database)
        self.backups = ManageBackups(
            self.repository,
            folders,
            self.charts,
            self.progress,
            self.sessions,
            self.views,
            self.stash,
            self.spent,
            self.files,
            self.photo_repository,
            self.photo_files,
            self.store,
            ZipBackupArchive(),
            lambda: NOW,
        )

    def add_full(self, name: str) -> int:
        """Add a project with something in every table and a synthetic file."""
        project_id = self.projects.create(name).id
        self.projects.set_designer(project_id, "Ana", "Livro")
        self.projects.pause(project_id)
        self.repository.record_access(project_id, OLD)
        self.charts.save(project_id, CHART)
        self.progress.apply(project_id, DONE, set())
        for session in SESSIONS:
            self.sessions.add(project_id, session)
        self.views.save(project_id, VIEW)
        folder = self.folder.project_chart_dir(project_id)
        (folder / "gráfico.pdf").write_bytes(b"synthetic chart")
        return project_id

    def names(self) -> list[str]:
        return [p.name for p in self.repository.list_outside_trash()]

    def chart_files(self) -> list[Path]:
        return sorted(p for p in self.folder.root.glob("graficos/**/*"))


@pytest.fixture
def app(tmp_path: Path) -> Iterator[App]:
    folder = tmp_path / "one"
    with Database.open(folder / "t.db") as database:
        yield App(folder, database)


@pytest.fixture
def other(tmp_path: Path) -> Iterator[App]:
    folder = tmp_path / "two"
    with Database.open(folder / "t.db") as database:
        yield App(folder, database)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    return tmp_path / "backup.zip"


# Names


def test_imported_names_never_repeat() -> None:
    assert imported_name("Rosa", {"Lua"}) == "Rosa"
    assert imported_name("Rosa", {"Rosa"}) == "Rosa (importado)"
    taken = {"Rosa", "Rosa (importado)"}
    assert imported_name("Rosa", taken) == "Rosa (importado 2)"
    assert imported_name("Rosa (importado)", taken) == "Rosa (importado 2)"


@pytest.mark.parametrize(
    ("name", "safe"),
    [
        ("gráfico (2).pdf", "gráfico (2).pdf"),
        ("../x", ".._x"),
        ("a/b\\c:d?.png", "a_b_c_d_.png"),
        ("fim. ", "fim"),
        ("..", "arquivo"),
        ("con.pdf", "_con.pdf"),
        ("COM1", "_COM1"),
        ("a\nb", "a_b"),
    ],
)
def test_file_names_are_made_safe(name: str, safe: str) -> None:
    assert safe_file_name(name) == safe
    assert is_safe_file_name(safe)
    assert is_safe_file_name(name) == (name == safe)


def test_long_file_names_keep_the_extension() -> None:
    safe = safe_file_name("ç" * 300 + ".pdf")

    assert safe.endswith("ç.pdf")
    assert len(safe.encode()) <= 200
    assert is_safe_file_name(safe)


def test_suggested_names(app: App) -> None:
    day = NOW.astimezone().date().isoformat()
    project = app.projects.create("Rosa: 1/2")

    assert app.backups.suggested_name() == f"TramaTrack - tudo - {day}.zip"
    assert (
        app.backups.suggested_name(project.id) == f"TramaTrack - Rosa_ 1_2 - {day}.zip"
    )
    assert (
        backup_file_name("Rosa", date(2026, 1, 2))
        == "TramaTrack - Rosa - 2026-01-02.zip"
    )


# Export and import


def test_a_project_comes_back_whole_on_another_computer(
    app: App, other: App, path: Path
) -> None:
    project_id = app.add_full("Rosa")
    folder = app.folders.create("Flores")
    app.folders.move_project(project_id, folder.id)

    assert app.backups.export_project(project_id, path)
    assert other.backups.import_backup(path) == 1

    (project,) = other.repository.list_outside_trash()
    assert project.name == "Rosa"
    assert project.created_at == NOW
    assert project.last_accessed_at == OLD
    assert project.status == ProjectStatus.PAUSED
    assert project.designer == DesignerCredit("Ana", "Livro")
    assert project.folder_id is None
    assert other.folders.overview().folders == ()
    assert other.charts.load(project.id) == CHART
    assert other.progress.load(project.id) == DONE
    assert other.sessions.list(project.id) == SESSIONS
    assert other.views.load(project.id) == VIEW
    stored = other.folder.project_chart_path(project.id) / "gráfico.pdf"
    assert stored.read_bytes() == b"synthetic chart"


def test_the_backup_keeps_the_folder_name_and_the_version(app: App, path: Path) -> None:
    project_id = app.add_full("Rosa")
    app.folders.move_project(project_id, app.folders.create("Flores").id)

    app.backups.export_project(project_id, path)

    with zipfile.ZipFile(path) as archive:
        assert set(archive.namelist()) == {
            "backup.json",
            "projetos/1/projeto.json",
            "projetos/1/arquivos/gráfico.pdf",
        }
        manifest = json.loads(archive.read("backup.json"))
        project = json.loads(archive.read("projetos/1/projeto.json"))
    assert manifest == {"format": "tramatrack-backup", "version": 1, "projects": 1}
    assert project["folder"] == "Flores"


def test_a_project_without_chart_or_file(app: App, other: App, path: Path) -> None:
    project_id = app.projects.create("Vazio").id

    assert not app.backups.export_project(project_id, path)
    assert other.backups.import_backup(path) == 1

    (project,) = other.repository.list_outside_trash()
    assert other.charts.load(project.id) is None
    assert not other.folder.project_chart_path(project.id).exists()


def test_everything_includes_the_trash_with_a_new_deadline(
    app: App, other: App, path: Path
) -> None:
    app.add_full("Fica")
    gone = app.add_full("Apagado")
    app.repository.move_to_trash(gone, OLD)

    app.backups.export_all(path)
    assert other.backups.import_backup(path) == 2
    other.projects.purge_expired()

    assert other.names() == ["Fica"]
    (item,) = other.projects.list_trash()
    assert item.project.name == "Apagado"
    assert item.project.trashed_at == NOW
    assert item.days_left == 30


def test_everything_includes_the_skeins_and_the_import_keeps_the_ones_here(
    app: App, other: App, path: Path
) -> None:
    app.stash.save(("anchor", "901"), Stock(3))
    app.stash.save(("anchor", "902"), Stock(1))
    other.stash.save(("anchor", "902"), Stock(5))

    app.backups.export_all(path)
    other.backups.import_backup(path)

    with zipfile.ZipFile(path) as archive:
        assert json.loads(archive.read("backup.json"))["version"] == 2
    assert other.stash.load() == {
        ("anchor", "901"): Stock(3),
        ("anchor", "902"): Stock(5),
    }


def test_started_skeins_are_kept_by_the_backup(
    app: App, other: App, path: Path
) -> None:
    app.stash.save(("anchor", "901"), Stock(2, 2))
    app.stash.save(("anchor", "902"), Stock(0, 1))
    app.stash.save(("anchor", "913"), Stock(4))

    app.backups.export_all(path)
    other.backups.import_backup(path)

    with zipfile.ZipFile(path) as archive:
        assert json.loads(archive.read("backup.json"))["version"] == 3
    assert other.stash.load() == app.stash.load()


def test_the_skeins_spent_are_kept_by_the_backup(
    app: App, other: App, path: Path
) -> None:
    project_id = app.projects.create("Rosa").id
    red = ("anchor", "901")
    app.spent.save(project_id, {red: (True, False)}, {}, informed=[red])

    app.backups.export_project(project_id, path)
    other.backups.import_backup(path)

    (project,) = other.repository.list_outside_trash()
    assert other.spent.load(project.id) == {red: (True, False)}
    assert other.spent.informed(project.id) == {red}


def test_a_backup_made_before_the_skeins_spent_is_still_imported(
    app: App, other: App, path: Path
) -> None:
    app.backups.export_project(app.projects.create("Rosa").id, path)

    def older(data: dict[str, Any]) -> None:
        del data["spent"], data["informed"]

    rewrite(path, older, "projetos/1/projeto.json")

    assert other.backups.import_backup(path) == 1
    (project,) = other.repository.list_outside_trash()
    assert other.spent.load(project.id) == {}


def test_the_backup_of_one_project_has_no_skeins(app: App, path: Path) -> None:
    app.stash.save(("anchor", "901"), Stock(3))

    app.backups.export_project(app.projects.create("Rosa").id, path)

    with zipfile.ZipFile(path) as archive:
        assert "estoque.json" not in archive.namelist()


@pytest.mark.parametrize(
    "skeins",
    [
        [["anchor", "901", -1]],
        [["anchor", "901", 1000]],
        [["anchor", "901", 1], ["anchor", "0901", 2]],
        [["", "901", 1]],
        [["anchor", "901", 1, 4]],
        [["anchor", "901", 1, 1, 1]],
        "nothing",
    ],
    ids=[
        "negative",
        "too-many",
        "repeated",
        "no-brand",
        "bad-quarters",
        "too-long",
        "not-a-list",
    ],
)
def test_a_backup_with_wrong_skeins_is_refused(
    app: App, other: App, path: Path, skeins: object
) -> None:
    app.stash.save(("anchor", "901"), Stock(1))
    app.add_full("Rosa")
    app.backups.export_all(path)

    rewrite(path, lambda data: data.update(skeins=skeins), "estoque.json")

    refuses(other, path)
    assert other.stash.load() == {}


def test_import_keeps_what_exists_and_renames_repeated_names(
    app: App, path: Path
) -> None:
    first = app.add_full("Rosa")
    trashed = app.projects.create("Lua").id
    app.projects.delete(trashed)
    app.backups.export_all(path)
    before = app.repository.get(first), app.repository.get(trashed)

    app.backups.import_backup(path)
    app.backups.import_backup(path)

    assert sorted(app.names()) == ["Rosa", "Rosa (importado 2)", "Rosa (importado)"]
    assert {p.name for p in app.repository.list_trashed()} == {
        "Lua",
        "Lua (importado)",
        "Lua (importado 2)",
    }
    assert (app.repository.get(first), app.repository.get(trashed)) == before
    assert app.progress.load(first) == DONE


def test_import_keeps_the_order_of_the_list(app: App, other: App, path: Path) -> None:
    for name in ("a", "b", "c"):
        app.projects.create(name)

    app.backups.export_all(path)
    other.backups.import_backup(path)

    assert other.names() == app.names() == ["c", "b", "a"]


def test_files_that_only_differ_in_case_are_both_kept(
    app: App, other: App, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = app.projects.create("Rosa").id
    source = path.with_name("source")
    source.write_bytes(b"x")
    files = [
        BackupFile(name, lambda: source.open("rb"))
        for name in ("A.pdf", "a.pdf", "b:c.pdf")
    ]
    monkeypatch.setattr(app.files, "list", lambda _: files)

    app.backups.export_project(project_id, path)
    other.backups.import_backup(path)

    names = {p.name for p in other.chart_files() if p.is_file()}
    assert names == {"A.pdf", "a (2).pdf", "b_c.pdf"}


def test_a_project_in_the_trash_is_not_exported_alone(app: App, path: Path) -> None:
    project_id = app.projects.create("Lua").id
    app.projects.delete(project_id)

    with pytest.raises(ProjectInTrashError):
        app.backups.export_project(project_id, path)


def test_a_failed_export_keeps_the_earlier_backup(
    app: App, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_id = app.add_full("Rosa")
    path.write_bytes(b"earlier")
    monkeypatch.setattr(zip_backup_archive, "MAX_FILE_BYTES", 3)

    with pytest.raises(InvalidBackupError):
        app.backups.export_project(project_id, path)

    assert path.read_bytes() == b"earlier"
    assert not list(path.parent.glob("*.tmp"))


# All or nothing


def test_a_failure_while_saving_imports_nothing(
    app: App, other: App, path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.add_full("Rosa")
    app.add_full("Lua")
    app.backups.export_all(path)
    # A chart folder left without a project must not be touched.
    orphan = other.folder.project_chart_dir(1) / "outro.pdf"
    orphan.write_bytes(b"other")
    adding = other.files.adding

    @contextmanager
    def failing() -> Iterator[Callable[[int, Sequence[BackupFile]], None]]:
        with adding() as add:
            calls = []

            def add_or_fail(project_id: int, files: Sequence[BackupFile]) -> None:
                add(project_id, files)
                calls.append(project_id)
                if len(calls) == 2:
                    raise OSError("disk full")

            yield add_or_fail

    monkeypatch.setattr(other.files, "adding", failing)

    with pytest.raises(OSError, match="disk full"):
        other.backups.import_backup(path)

    assert other.names() == []
    assert [p for p in other.chart_files() if p.is_file()] == [orphan]
    assert len(other.chart_files()) == 2


# Files that are not valid backups


def rewrite(
    path: Path,
    edit: Callable[[dict[str, Any]], object] = lambda _: None,
    entry: str = "projetos/1/projeto.json",
    extra: dict[str, bytes] | None = None,
    skip: str = "",
) -> None:
    """Change the JSON of an entry, add entries or leave one out."""
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    data = json.loads(entries[entry])
    edit(data)
    entries[entry] = json.dumps(data).encode()
    entries.pop(skip, None)
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in {**entries, **(extra or {})}.items():
            archive.writestr(name, content)


@pytest.fixture
def full(app: App, path: Path) -> Path:
    app.backups.export_project(app.add_full("Rosa"), path)
    return path


def refuses(app: App, path: Path) -> None:
    with pytest.raises(InvalidBackupError):
        app.backups.import_backup(path)
    assert app.names() == []
    assert app.chart_files() == []


def test_a_rewritten_backup_is_still_valid(full: Path, other: App) -> None:
    rewrite(full)

    assert other.backups.import_backup(full) == 1


def test_files_that_are_not_backups_are_refused(other: App, tmp_path: Path) -> None:
    text = tmp_path / "text.zip"
    text.write_text("not a zip")
    plain = tmp_path / "plain.zip"
    with zipfile.ZipFile(plain, "w") as archive:
        archive.writestr("photo.png", b"x")

    for path in (text, plain, tmp_path / "missing.zip"):
        refuses(other, path)


def test_a_damaged_backup_is_refused(full: Path, other: App) -> None:
    content = full.read_bytes()
    with zipfile.ZipFile(full) as archive:
        info = archive.getinfo("projetos/1/arquivos/gráfico.pdf")
    start = info.header_offset + 30 + len(info.filename.encode()) + 24
    broken = bytearray(content)
    broken[start] ^= 0xFF
    full.write_bytes(bytes(broken))
    refuses(other, full)

    full.write_bytes(content[: len(content) // 2])
    refuses(other, full)


def test_a_newer_version_is_told_apart(full: Path, other: App) -> None:
    rewrite(full, lambda d: d.update(version=5, projects="?"), "backup.json")

    with pytest.raises(BackupTooNewError):
        other.backups.import_backup(full)


@pytest.mark.parametrize(
    "name",
    ["../../evil.pdf", "projetos/1/arquivos/../../x", "C:/evil", "leia-me.txt"],
)
def test_unexpected_entries_are_refused(full: Path, other: App, name: str) -> None:
    rewrite(full, extra={name: b"x"})

    refuses(other, full)


@pytest.mark.parametrize("name", ["../x.pdf", "a/b.pdf", "C:x", "NUL", "", "a\\b"])
def test_unsafe_file_names_are_refused(full: Path, other: App, name: str) -> None:
    rewrite(
        full,
        lambda d: d["files"].append(name),
        extra={f"projetos/1/arquivos/{name}": b"x"},
    )

    refuses(other, full)


def test_a_missing_file_is_refused(full: Path, other: App) -> None:
    rewrite(full, skip="projetos/1/arquivos/gráfico.pdf")

    refuses(other, full)


@pytest.mark.parametrize(
    ("limit", "value"),
    [
        ("MAX_PROJECTS", 0),
        ("MAX_FILES", 0),
        ("MAX_MANIFEST_BYTES", 10),
        ("MAX_PROJECT_BYTES", 10),
        ("MAX_FILE_BYTES", 10),
        ("MAX_TOTAL_BYTES", 10),
        ("MAX_SIDE", 2),
    ],
)
def test_limits(
    full: Path, other: App, monkeypatch: pytest.MonkeyPatch, limit: str, value: int
) -> None:
    monkeypatch.setattr(zip_backup_archive, limit, value)

    refuses(other, full)


@pytest.mark.parametrize(
    "edit",
    [
        lambda d: d.pop("name"),
        lambda d: d.update(name="  "),
        lambda d: d.update(name="a\0"),
        lambda d: d.update(name="\ud800"),
        lambda d: d.update(name=3),
        lambda d: d.update(created_at="2026-01-01T00:00:00"),
        lambda d: d.update(created_at="0001-01-01T00:00:00+00:00"),
        lambda d: d.update(status="lost"),
        lambda d: d.update(in_trash=1),
        lambda d: d["chart"].update(cols=4),
        lambda d: d["chart"].update(corners=[[0, 0]] * 4),
        lambda d: d["chart"]["corners"][0].__setitem__(0, float("nan")),
        lambda d: d["chart"]["cells"][0].__setitem__(0, 9),
        lambda d: d["chart"]["cells"][0].__setitem__(0, 0.0),
        lambda d: d["chart"]["done"][0].append(3),
        lambda d: d["chart"]["done"].append([0]),
        lambda d: d["chart"]["colors"][0].update(rgb=[0, 0, 256]),
        lambda d: d["chart"]["halves"].append([5, 0, 0]),
        lambda d: d["sessions"][0].update(seconds=-1),
        lambda d: d["sessions"][0].update(ended_at="2020-01-01T00:00:00+00:00"),
        lambda d: d["sessions"][1].update(stitches=[[0, 10**30]]),
        lambda d: d["view"].update(active_color=2),
        lambda d: d["view"].update(cell_size=float("inf")),
    ],
)
def test_invalid_data_is_refused(
    full: Path, other: App, edit: Callable[[dict[str, Any]], object]
) -> None:
    rewrite(full, edit)

    refuses(other, full)


# Screens


@dataclass
class Dialogs:
    target: Path | None
    source: Path | None
    suggested: str = ""

    def choose_target(self, name: str) -> Path | None:
        self.suggested = name
        return self.target

    def choose_backup(self) -> Path | None:
        return self.source


@pytest.fixture
def dialogs(path: Path) -> Dialogs:
    return Dialogs(path, path)


@pytest.fixture
def window(qapp: QApplication, app: App, dialogs: Dialogs) -> Iterator[MainWindow]:
    app.add_full("Rosa")
    main_window = MainWindow(
        app.projects,
        app.folders,
        backups=app.backups,
        choose_backup_target=dialogs.choose_target,
        choose_backup=dialogs.choose_backup,
    )
    yield main_window
    main_window.deleteLater()


def export_from_menu(window: MainWindow) -> None:
    menu = window.projects_page.cards[0].build_menu()
    next(a for a in menu.actions() if a.text() == "Exportar backup").trigger()


def test_settings_page_has_the_backup_card(window: MainWindow) -> None:
    window.sidebar.buttons[Screen.SETTINGS].click()

    page = window.settings_page
    assert window._areas.currentWidget() is page
    assert page.heading.text() == "Configurações"
    assert page.export_button.text() == "Exportar tudo"
    assert page.import_button.text() == "Importar backup"


def test_export_from_the_menu_of_a_project(
    window: MainWindow, dialogs: Dialogs, path: Path
) -> None:
    export_from_menu(window)

    assert dialogs.suggested.startswith("TramaTrack - Rosa - ")
    toast = window.projects_page.toast
    first, *warning = toast.message.text().split("\n")
    assert first == "Backup salvo em backup.zip."
    assert " ".join(warning) == COPYRIGHT_WARNING
    assert toast.undo_button.isHidden()
    assert zipfile.is_zipfile(path)


def test_cancel_exports_and_imports_nothing(
    window: MainWindow, app: App, dialogs: Dialogs, path: Path
) -> None:
    dialogs.target = dialogs.source = None

    export_from_menu(window)
    window.settings_page.export_button.click()
    window.settings_page.import_button.click()

    assert not path.exists()
    assert window.settings_page.toast.isHidden()
    assert app.names() == ["Rosa"]


def test_export_everything_and_import_it(window: MainWindow, app: App) -> None:
    page = window.settings_page
    app.projects.create("Lua")

    page.export_button.click()
    assert page.toast.message.text().startswith("Backup salvo em backup.zip.")
    page.import_button.click()
    assert page.toast.message.text() == "2 projetos importados."
    assert page.toast.undo_button.isHidden()

    window.sidebar.buttons[Screen.PROJECTS].click()
    names = {card.project_name for card in window.projects_page.cards}
    assert names == {"Rosa", "Lua", "Rosa (importado)", "Lua (importado)"}


def test_messages_of_the_failures(
    window: MainWindow,
    app: App,
    dialogs: Dialogs,
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    page = window.settings_page
    dialogs.target = path.parent / "missing" / "backup.zip"
    page.export_button.click()
    assert page.toast.message.text() == "Não foi possível salvar o backup."

    path.write_bytes(b"photo")
    page.import_button.click()
    assert page.toast.message.text() == (
        "Este arquivo não é um backup do TramaTrack ou está danificado. "
        "Nada foi importado."
    )

    dialogs.target = path
    export_from_menu(window)
    page.import_button.click()
    assert page.toast.message.text() == "1 projeto importado."

    def fail(*_: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(app.store, "add_all", fail)
        page.import_button.click()
    assert page.toast.message.text() == "Nada foi importado."

    rewrite(path, lambda d: d.update(version=5), "backup.json")
    page.import_button.click()
    assert page.toast.message.text() == (
        "Este backup foi feito por uma versão mais nova do TramaTrack. "
        "Atualize o app para importar."
    )


def test_an_imported_name_is_the_only_change(full: Path) -> None:
    with ZipBackupArchive().read(full) as contents:
        (backup,) = contents.projects
        assert replace(backup, files=()).done == DONE
