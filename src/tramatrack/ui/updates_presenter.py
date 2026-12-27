"""Connects the notice of a new version and its card to the use cases."""

import threading
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from tramatrack.application.ports import (
    InstallerOpenError,
    Release,
    ReleaseCheckError,
    UnsafeInstallerError,
    UpdateDownloadError,
)
from tramatrack.application.updates import ManageUpdates
from tramatrack.ui.settings_page import SettingsPage
from tramatrack.ui.update_notice import UpdateNotice

CHECKING = "Verificando se há uma versão nova…"
UP_TO_DATE = "Você já tem a versão mais nova."
NOT_CHECKED = (
    "Não foi possível verificar se há uma versão nova. "
    "Confira a internet e abra esta tela de novo."
)
NOT_DOWNLOADED = (
    "Não foi possível baixar a atualização. Confira a internet e tente de novo."
)
NOT_SAFE = (
    "Não foi possível confirmar que o arquivo da atualização é o publicado, "
    "então ele não foi aberto. Nada mudou no app. Tente de novo mais tarde."
)
NOT_OPENED = "Não foi possível abrir o instalador. Tente de novo."

WAIT_FOR_DIALOG_MS = 500
"""How often to look whether the person closed the window that is open."""

Runner = Callable[[Callable[[], None]], None]
"""Runs something slow away from the screen."""


def run_in_background(work: Callable[[], None]) -> None:
    """Run in a thread that never holds the app open.

    Args:
        work: What to run.
    """
    threading.Thread(target=work, daemon=True).start()


class UpdatesPresenter(QObject):
    """Look for a new version, tell the person and install it when asked."""

    # The work runs in another thread; signals bring its results to this one.
    _checked = Signal(object)
    _check_failed = Signal()
    _progressed = Signal(int)
    _downloaded = Signal(object)
    _failed = Signal(str)

    def __init__(
        self,
        notice: UpdateNotice,
        settings_page: SettingsPage,
        updates: ManageUpdates,
        import_open: Callable[[], bool],
        leave: Callable[[], object],
        parent: QWidget,
        run: Runner = run_in_background,
        ask_leave_import: Callable[[], bool] | None = None,
        open_page: Callable[[str], object] | None = None,
    ) -> None:
        """Connect the notice and the card.

        Args:
            notice: The notice above the screens.
            settings_page: The "Configurações" screen.
            updates: Use cases for updates.
            import_open: Whether a chart is being imported, which closing the
                app would lose.
            leave: Closes the app.
            parent: The window, which owns the presenter.
            run: Runs the network calls. Tests pass one that does not wait.
            ask_leave_import: Asks whether to close and lose the import.
                Defaults to a question box.
            open_page: Opens a web page. Defaults to the browser.
        """
        super().__init__(parent)
        self._window = parent
        self._notice = notice
        self._settings_page = settings_page
        self._updates = updates
        self._import_open = import_open
        self._leave = leave
        self._run = run
        self._ask_leave_import = ask_leave_import or self._ask_leave_import_box
        self._open_page = open_page or self._open_in_browser
        self._release: Release | None = None
        self._installer: Path | None = None
        self._busy = False
        self._checked.connect(self._show_check)
        self._check_failed.connect(self._show_check_failure)
        self._progressed.connect(self._show_progress)
        self._downloaded.connect(self._install)
        self._failed.connect(self._show_failure)
        notice.update_requested.connect(self.update)
        settings_page.update_requested.connect(self.update)

    def check(self) -> None:
        """Look for a new version, unless one is already known."""
        if self._busy or self._release is not None:
            return
        self._busy = True
        self._settings_page.show_update(CHECKING, can_update=False)
        self._run(self._look)

    def update(self) -> None:
        """Download the new version, open its installer and close the app."""
        release = self._release
        if self._busy or release is None:
            return
        if not self._updates.can_install:
            # From the source code there is nothing an installer could update.
            self._open_page(release.page_url)
            return
        self._busy = True
        if self._installer is not None:
            self._install(self._installer)
            return
        self._show_progress(0)
        self._run(lambda: self._download(release))

    # These two run away from the screen and only emit signals.

    def _look(self) -> None:
        try:
            release = self._updates.newer()
        except ReleaseCheckError:
            self._check_failed.emit()
        else:
            self._checked.emit(release)

    def _download(self, release: Release) -> None:
        try:
            path = self._updates.download(release, self._progressed.emit)
        except UpdateDownloadError:
            self._failed.emit(NOT_DOWNLOADED)
        except UnsafeInstallerError:
            self._failed.emit(NOT_SAFE)
        else:
            self._downloaded.emit(path)

    def _show_check(self, release: Release | None) -> None:
        self._busy = False
        self._release = release
        if release is None:
            self._settings_page.show_update(UP_TO_DATE, can_update=False)
        else:
            self._show(f"Há uma versão nova do TramaTrack: {release.version}.")

    def _show_check_failure(self) -> None:
        # Only Configurações tells: without internet the app just works.
        self._busy = False
        self._settings_page.show_update(NOT_CHECKED, can_update=False)

    def _show_progress(self, percent: int) -> None:
        self._show(f"Baixando a atualização… {percent}%", can_update=False)

    def _show_failure(self, text: str) -> None:
        self._busy = False
        self._installer = None
        self._show(text)

    def _show(self, text: str, can_update: bool = True) -> None:
        self._notice.show_text(text, can_update)
        self._settings_page.show_update(text, can_update)

    def _install(self, path: Path) -> None:
        """Open the installer and leave, without losing what is not saved."""
        release = self._release
        if release is None:
            return
        self._installer = path
        if QApplication.activeModalWidget() is not None:
            # Something is being answered or chosen: wait until it is done.
            self._show(
                "A atualização está pronta e começa quando a janela aberta for "
                "fechada.",
                can_update=False,
            )
            QTimer.singleShot(WAIT_FOR_DIALOG_MS, self, lambda: self._install(path))
            return
        if self._import_open() and not self._ask_leave_import():
            self._busy = False
            self._show("A atualização está pronta para instalar.")
            return
        try:
            self._updates.open_installer(release, path)
        except UnsafeInstallerError:
            self._show_failure(NOT_SAFE)
        except InstallerOpenError:
            self._show_failure(NOT_OPENED)
        else:
            self._leave()

    def _ask_leave_import_box(self) -> bool:
        box = QMessageBox(self._window)
        box.setWindowTitle("Atualizar o TramaTrack")
        box.setText("Fechar o app para atualizar?")
        box.setInformativeText(
            "O gráfico que você está importando ainda não virou um projeto. "
            "Se o app fechar agora, essa importação se perde."
        )
        stay = box.addButton("Continuar importando", QMessageBox.ButtonRole.RejectRole)
        leave = box.addButton("Fechar e atualizar", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(stay)
        box.setEscapeButton(stay)
        box.exec()
        return box.clickedButton() is leave

    @staticmethod
    def _open_in_browser(url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))
