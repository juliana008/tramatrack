"""Connects the backup buttons to the backup use cases (RF49)."""

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QWidget

from tramatrack.application.backup import ManageBackups
from tramatrack.application.ports import BackupTooNewError, InvalidBackupError
from tramatrack.application.projects import ProjectInTrashError, ProjectNotFoundError
from tramatrack.ui.screens import ProjectsPage
from tramatrack.ui.settings_page import COPYRIGHT_WARNING, SettingsPage
from tramatrack.ui.toast import Toast

FILE_FILTER = "Backup do TramaTrack (*.zip)"
NOT_SAVED = "Não foi possível salvar o backup."
NOT_A_BACKUP = (
    "Este arquivo não é um backup do TramaTrack ou está danificado. Nada foi importado."
)
TOO_NEW = (
    "Este backup foi feito por uma versão mais nova do TramaTrack. "
    "Atualize o app para importar."
)
NOTHING_IMPORTED = "Nada foi importado."
"""Shown when the backup is good but this computer could not save it."""


class BackupPresenter:
    """Ask for the file, call the use cases and show the result.

    Qt holds the connected methods weakly: keep a reference to the presenter
    for as long as the pages are shown.
    """

    def __init__(
        self,
        settings_page: SettingsPage,
        projects_page: ProjectsPage,
        backups: ManageBackups,
        choose_target: Callable[[str], Path | None] | None = None,
        choose_backup: Callable[[], Path | None] | None = None,
    ) -> None:
        """Connect the pages.

        Args:
            settings_page: The "Configurações" screen.
            projects_page: The "Projetos" screen, for "Exportar backup".
            backups: Use cases for backups.
            choose_target: Asks where to save, given the suggested name, or
                returns None on cancel. Defaults to the system file dialog.
            choose_backup: Asks for the backup to import, or returns None on
                cancel. Defaults to the system file dialog.
        """
        self._settings_page = settings_page
        self._projects_page = projects_page
        self._backups = backups
        self._choose_target = choose_target or self._ask_target
        self._choose_backup = choose_backup or self._ask_backup
        settings_page.export_requested.connect(self._export_all)
        settings_page.import_requested.connect(self._import)
        projects_page.backup_requested.connect(self._export_project)

    def _export_all(self) -> None:
        self._export(
            self._settings_page.toast,
            self._backups.suggested_name(),
            self._backups.export_all,
        )

    def _export_project(self, project_id: int) -> None:
        try:
            name = self._backups.suggested_name(project_id)
        except (ProjectNotFoundError, ProjectInTrashError):
            return
        self._export(
            self._projects_page.toast,
            name,
            lambda path: self._backups.export_project(project_id, path),
        )

    def _export(self, toast: Toast, name: str, run: Callable[[Path], bool]) -> None:
        path = self._choose_target(name)
        if path is None:
            return
        try:
            with _waiting():
                has_files = run(path)
        except (InvalidBackupError, OSError, sqlite3.Error):
            toast.show_message(NOT_SAVED, can_undo=False)
            return
        text = f"Backup salvo em {path.name}."
        if has_files:
            # One sentence per line, so that the notice fits the window.
            text += "\n" + COPYRIGHT_WARNING.replace(". ", ".\n")
        toast.show_message(text, can_undo=False)

    def _import(self) -> None:
        path = self._choose_backup()
        if path is None:
            return
        try:
            with _waiting():
                count = self._backups.import_backup(path)
        except InvalidBackupError:
            text = NOT_A_BACKUP
        except BackupTooNewError:
            text = TOO_NEW
        except (OSError, sqlite3.Error):
            text = NOTHING_IMPORTED
        else:
            text = (
                "1 projeto importado."
                if count == 1
                else f"{count} projetos importados."
            )
        self._settings_page.toast.show_message(text, can_undo=False)

    def _ask_target(self, name: str) -> Path | None:
        dialog = _file_dialog(self._settings_page.window(), "Exportar backup")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix("zip")
        dialog.selectFile(name)
        return _chosen(dialog)

    def _ask_backup(self) -> Path | None:
        dialog = _file_dialog(self._settings_page.window(), "Importar backup")
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        return _chosen(dialog)


def _file_dialog(parent: QWidget, title: str) -> QFileDialog:
    documents = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DocumentsLocation
    )
    return QFileDialog(parent, title, documents, FILE_FILTER)


def _chosen(dialog: QFileDialog) -> Path | None:
    accepted = dialog.exec() == QFileDialog.DialogCode.Accepted
    names = dialog.selectedFiles() if accepted else []
    dialog.deleteLater()
    return Path(names[0]) if names else None


@contextmanager
def _waiting() -> Iterator[None]:
    """Show the wait cursor while a backup is written or read."""
    QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()
