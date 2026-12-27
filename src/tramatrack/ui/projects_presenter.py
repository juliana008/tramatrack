"""Connects the Projetos screen to the project and folder use cases (RF03)."""

from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox

from tramatrack.application.folders import (
    DeletedFolder,
    FolderNotFoundError,
    ManageFolders,
)
from tramatrack.application.photos import AddedPhotos, ManagePhotos
from tramatrack.application.projects import (
    ManageProjects,
    ProjectInTrashError,
    ProjectNotFoundError,
)
from tramatrack.domain.fabric_setup import DEFAULT_FABRIC_SETUP, FabricSetup
from tramatrack.domain.project import (
    InvalidProjectNameError,
    Project,
    ProjectStatus,
)
from tramatrack.ui.chart_preview import ChartPreviews
from tramatrack.ui.folder_presenter import FolderPresenter
from tramatrack.ui.project_card import NO_FOLDER
from tramatrack.ui.screens import ProjectsPage
from tramatrack.ui.widgets import wait_cursor

STALE = (ProjectNotFoundError, ProjectInTrashError, FolderNotFoundError)


class ProjectsPresenter:
    """Forward the screen's requests to the use cases and show the result.

    Every action shows a notice with "Desfazer" that reverts that action.
    Opening a new copy takes its notice away, because undoing "Duplicar"
    deletes the copy for good.
    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the page is shown.
    """

    def __init__(
        self,
        page: ProjectsPage,
        projects: ManageProjects,
        folders: ManageFolders,
        open_project: Callable[[int], None],
        previews: ChartPreviews | None = None,
        default_fabric_setup: Callable[[], FabricSetup] = lambda: DEFAULT_FABRIC_SETUP,
        photos: ManagePhotos | None = None,
        choose_photos: Callable[[], list[Path]] | None = None,
    ) -> None:
        """Connect the page and show the current projects.

        Args:
            page: The Projetos screen.
            projects: Use cases for projects.
            folders: Use cases for folders.
            open_project: Called with the identifier of a project to open it.
            previews: Pictures of the charts; None shows empty grids.
            default_fabric_setup: Gives the fabric and strands of the projects
                that never had them.
            photos: Use cases for photos. Without them no photo is added.
            choose_photos: Asks for the photos to add. Defaults to the system
                file dialog.
        """
        self._previews = previews
        self._photos = photos
        self._choose_photos = choose_photos or self._ask_photos
        self._default_fabric_setup = default_fabric_setup
        self._page = page
        self._projects = projects
        self._folders = folders
        self._open_project = open_project
        self._selected: int | None = None
        self._search = ""
        self._status: ProjectStatus | None = None
        self._shown: dict[int, Project] = {}
        self._undo: Callable[[], object] | None = None
        self._undoable_copy: int | None = None
        self.folder_presenter = FolderPresenter(
            page.column, folders, self._folder_deleted
        )

        column = page.column
        column.folder_selected.connect(self._select)
        column.create_requested.connect(self._folders_changed)
        column.rename_requested.connect(self._folders_changed)
        page.open_requested.connect(self._open)
        page.rename_requested.connect(self._rename)
        page.duplicate_requested.connect(self._duplicate)
        page.move_requested.connect(self._move)
        page.trash_requested.connect(self._trash)
        page.pause_requested.connect(self._pause)
        page.resume_requested.connect(self._resume)
        page.fabric_requested.connect(self._change_fabric)
        page.photos_requested.connect(self._add_photos)
        page.filters_changed.connect(self._filter)
        page.toast.undo_requested.connect(self._undo_last)
        self.refresh()

    def refresh(self) -> None:
        """Show the folders, their counts and the projects as saved now."""
        self.folder_presenter.refresh()
        self._show_projects()

    def _show_projects(self) -> None:
        overview = self._folders.overview()
        folder_names = {item.folder.id: item.folder.name for item in overview.folders}
        summaries = self._projects.list_projects(
            self._selected, self._search, self._status, folder_names
        )
        self._shown = {s.project.id: s.project for s in summaries}
        self._page.show_projects(
            summaries,
            [(item.folder.id, item.folder.name) for item in overview.folders],
            has_projects=overview.all_projects > 0,
            has_folders=bool(overview.folders),
            filtered=bool(self._search.strip()) or self._status is not None,
            previews={
                project.id: preview
                for project in self._shown.values()
                if self._previews is not None
                and (preview := self._previews.of(project)) is not None
            },
        )

    def _select(self, folder_id: object) -> None:
        self._selected = folder_id if isinstance(folder_id, int) else None
        self._show_projects()

    def _filter(self, search: str, status: object) -> None:
        self._search = search
        self._status = status if isinstance(status, ProjectStatus) else None
        self._show_projects()

    def _pause(self, project_id: int) -> None:
        self._change_status(project_id, "pausado", True)

    def _resume(self, project_id: int) -> None:
        self._change_status(project_id, "em andamento", False)

    def _change_status(self, project_id: int, label: str, pause: bool) -> None:
        old = self._shown.get(project_id)
        change, revert = (
            (self._projects.pause, self._projects.resume)
            if pause
            else (self._projects.resume, self._projects.pause)
        )
        try:
            change(project_id)
        except STALE:
            self.refresh()
            return
        name = old.name if old is not None else "O projeto"
        self._notify(f"“{name}” ficou {label}.", lambda: revert(project_id))

    def _folders_changed(self, *_: object) -> None:
        self._show_projects()

    def _folder_deleted(self, deleted: DeletedFolder) -> None:
        self._notify(
            f"Pasta “{deleted.folder.name}” excluída.",
            lambda: self._folders.restore(deleted),
        )

    def _notify(self, text: str, undo: Callable[[], object]) -> None:
        self._undo = undo
        self._undoable_copy = None
        self.refresh()
        self._page.toast.show_message(text)

    def _undo_last(self) -> None:
        undo, self._undo = self._undo, None
        if undo is None:
            return
        with suppress(*STALE):
            undo()
        self.refresh()

    def _open(self, project_id: int) -> None:
        try:
            self._projects.open(project_id)
        except STALE:
            self.refresh()
            return
        if project_id == self._undoable_copy:
            self._undo = self._undoable_copy = None
            self._page.toast.hide()
        self._open_project(project_id)
        self._show_projects()

    def _rename(self, project_id: int, name: str) -> None:
        old = self._shown.get(project_id)
        try:
            renamed = self._projects.rename(project_id, name)
        except InvalidProjectNameError:
            return
        except STALE:
            self.refresh()
            return
        if old is None or renamed.name == old.name:
            self.refresh()
            return
        self._notify(
            f"Renomeado para “{renamed.name}”.",
            lambda: self._projects.rename(project_id, old.name),
        )

    def _duplicate(self, project_id: int) -> None:
        old = self._shown.get(project_id)
        keep = self._page.ask_keep_progress(
            old.name if old is not None else "este projeto"
        )
        if keep is None:
            return
        try:
            copy = self._projects.duplicate(project_id, keep)
        except STALE:
            self.refresh()
            return
        self._notify(
            f"Cópia criada, {'com' if keep else 'sem'} o progresso: “{copy.name}”.",
            lambda: self._projects.discard_duplicate(copy.id),
        )
        self._undoable_copy = copy.id

    def _change_fabric(self, project_id: int) -> None:
        old = self._shown.get(project_id)
        if old is None:
            return
        current = old.fabric_setup or self._default_fabric_setup()
        chosen = self._page.ask_fabric_setup(current)
        if chosen is None or chosen == current:
            return
        try:
            self._projects.set_fabric_setup(project_id, chosen)
        except STALE:
            self.refresh()
            return
        self._notify(
            f"Tecido e fios de “{old.name}” atualizados.",
            lambda: self._projects.set_fabric_setup(project_id, old.fabric_setup),
        )

    def _add_photos(self, project_id: int) -> None:
        old = self._shown.get(project_id)
        if old is None or self._photos is None:
            return
        sources = self._choose_photos()
        if not sources:
            return
        try:
            with wait_cursor():
                result = self._photos.add(project_id, sources)
        except STALE:
            self.refresh()
            return
        if result.failed:
            self._warn_failed(result)
        if not result.photos:
            return
        count = len(result.photos)
        added = "1 foto adicionada" if count == 1 else f"{count} fotos adicionadas"
        self._notify(
            f"{added} a “{old.name}”.",
            lambda: self._remove_photos(result),
        )

    def _remove_photos(self, result: AddedPhotos) -> None:
        if self._photos is not None:
            with suppress(OSError):
                for photo in result.photos:
                    self._photos.remove(photo.id)

    def _ask_photos(self) -> list[Path]:
        names, _ = QFileDialog.getOpenFileNames(
            self._page, "Adicionar fotos", "", "Fotos (*.jpg *.jpeg *.png)"
        )
        return [Path(name) for name in names]

    def _warn_failed(self, result: AddedPhotos) -> None:
        box = QMessageBox(self._page)
        box.setWindowTitle("Adicionar fotos")
        # The file names come from the person: never read them as rich text.
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText("Não foi possível adicionar estas fotos")
        box.setInformativeText(
            f"{', '.join(result.failed)}\n\nUse fotos em JPG ou PNG que abram "
            "normalmente e verifique se há espaço livre no disco."
        )
        box.exec()

    def _move(self, project_id: int, folder_id: object) -> None:
        target = folder_id if isinstance(folder_id, int) else None
        old = self._shown.get(project_id)
        if old is None or old.folder_id == target:
            return
        try:
            self._folders.move_project(project_id, target)
        except STALE:
            self.refresh()
            return
        names = {c.folder.id: c.folder.name for c in self._folders.overview().folders}
        where = NO_FOLDER if target is None else names.get(target, NO_FOLDER)
        self._notify(
            f"“{old.name}” foi para {where}.",
            lambda: self._folders.move_project(project_id, old.folder_id),
        )

    def _trash(self, project_id: int) -> None:
        old = self._shown.get(project_id)
        try:
            self._projects.delete(project_id)
        except STALE:
            self.refresh()
            return
        name = old.name if old is not None else "O projeto"
        self._notify(
            f"“{name}” foi para a lixeira.",
            lambda: self._projects.restore(project_id),
        )
