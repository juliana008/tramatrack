"""Connects the "Lixeira" screen to the project use cases (RF50)."""

from collections.abc import Callable
from contextlib import suppress
from datetime import datetime

from tramatrack.application.folders import ManageFolders
from tramatrack.application.projects import (
    ManageProjects,
    ProjectInTrashError,
    ProjectNotFoundError,
    ProjectNotInTrashError,
    TrashedProject,
)
from tramatrack.ui.chart_preview import ChartPreviews
from tramatrack.ui.trash_page import TrashPage

STALE = (ProjectNotFoundError, ProjectInTrashError, ProjectNotInTrashError)


class TrashPresenter:
    """Forward the screen's requests to the use cases and show the result.

    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the page is shown.
    """

    def __init__(
        self,
        page: TrashPage,
        projects: ManageProjects,
        folders: ManageFolders,
        previews: ChartPreviews | None = None,
    ) -> None:
        """Connect the page.

        Args:
            page: The "Lixeira" screen.
            projects: Use cases for projects.
            folders: Use cases for folders, for the folder names.
            previews: Pictures of the charts; None shows empty grids.
        """
        self._previews = previews
        self._page = page
        self._projects = projects
        self._folders = folders
        self._shown: dict[int, TrashedProject] = {}
        self._undo: Callable[[], object] | None = None
        page.restore_requested.connect(self._restore)
        page.delete_requested.connect(self._delete)
        page.empty_requested.connect(self._empty)
        page.toast.undo_requested.connect(self._undo_last)

    def open(self) -> None:
        """Delete what has expired and show the rest, as the screen opens."""
        self._page.toast.hide()
        self._undo = None
        self._projects.purge_expired()
        self.refresh()

    def refresh(self) -> None:
        """Show the deleted projects as they are saved now."""
        items = self._projects.list_trash()
        self._shown = {item.project.id: item for item in items}
        self._page.show_items(
            items,
            {
                count.folder.id: count.folder.name
                for count in self._folders.overview().folders
            },
            {
                item.project.id: preview
                for item in items
                if self._previews is not None
                and (preview := self._previews.of(item.project)) is not None
            },
        )

    def _restore(self, project_id: int) -> None:
        item = self._shown.get(project_id)
        if item is None or item.project.trashed_at is None:
            return
        trashed_at: datetime = item.project.trashed_at
        try:
            self._projects.restore(project_id)
        except STALE:
            self.refresh()
            return
        self._undo = lambda: self._projects.undo_restore(project_id, trashed_at)
        self.refresh()
        self._page.toast.show_message(f"“{item.project.name}” voltou para Projetos.")

    def _delete(self, project_id: int) -> None:
        item = self._shown.get(project_id)
        if item is None or not self._page.confirm_delete(
            item.project.name, item.photos
        ):
            return
        name = item.project.name
        text = f"“{name}” foi apagado para sempre."
        try:
            self._projects.delete_forever(project_id)
        except STALE:
            self.refresh()
            return
        except OSError:
            text = f"Não foi possível apagar “{name}”."
        self._finish(text)

    def _empty(self) -> None:
        photos = sum(item.photos for item in self._shown.values())
        if not self._shown or not self._page.confirm_empty(len(self._shown), photos):
            return
        failed = self._projects.empty_trash()
        self._finish(
            "Não foi possível apagar tudo." if failed else "Lixeira esvaziada."
        )

    def _finish(self, text: str) -> None:
        self._undo = None
        self.refresh()
        self._page.toast.show_message(text, can_undo=False)

    def _undo_last(self) -> None:
        undo, self._undo = self._undo, None
        if undo is None:
            return
        with suppress(*STALE):
            undo()
        self.refresh()
