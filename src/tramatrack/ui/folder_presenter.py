"""Connects the "Pastas" column to the folder use cases (RF02)."""

from collections.abc import Callable

from tramatrack.application.folders import DeletedFolder, ManageFolders
from tramatrack.domain.folder import DuplicateFolderNameError, InvalidFolderNameError
from tramatrack.ui.folder_column import EMPTY_NAME, FolderColumn

DUPLICATE_NAME = "Já existe uma pasta com esse nome."


class FolderPresenter:
    """Forward the column's requests to ManageFolders and show the result.

    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the column is shown.
    """

    def __init__(
        self,
        column: FolderColumn,
        folders: ManageFolders,
        deleted: Callable[[DeletedFolder], None] | None = None,
    ) -> None:
        """Connect the column and show the current folders.

        Args:
            column: The "Pastas" column.
            folders: Use cases for folders.
            deleted: Called after a folder is deleted, to offer "Desfazer".
        """
        self._deleted = deleted
        self._column = column
        self._folders = folders
        column.create_requested.connect(self._create)
        column.rename_requested.connect(self._rename)
        column.delete_requested.connect(self._delete)
        self.refresh()

    def refresh(self) -> None:
        """Show the folders and counts as they are saved now."""
        self._column.show_overview(self._folders.overview())

    def _create(self, name: str) -> None:
        try:
            self._folders.create(name)
        except InvalidFolderNameError:
            self._column.show_error(EMPTY_NAME)
            return
        except DuplicateFolderNameError:
            self._column.show_error(DUPLICATE_NAME)
            return
        self.refresh()

    def _rename(self, folder_id: int, name: str) -> None:
        try:
            self._folders.rename(folder_id, name)
        except InvalidFolderNameError:
            self._column.show_error(EMPTY_NAME)
            return
        except DuplicateFolderNameError:
            self._column.show_error(DUPLICATE_NAME)
            return
        self.refresh()

    def _delete(self, folder_id: int) -> None:
        gone = self._folders.delete(folder_id)
        self.refresh()
        if self._deleted is not None:
            self._deleted(gone)
