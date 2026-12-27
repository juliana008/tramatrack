"""New versions of the app. Nothing here uses the network or runs an installer."""

import hashlib
import io
import json
import ssl
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import IO, Any
from urllib.error import URLError
from urllib.request import Request

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication, QDialog

import tramatrack
from tramatrack.application.chart_import import ChartImage, ChartKind
from tramatrack.application.ports import (
    InstallerFile,
    InstallerOpenError,
    Release,
    ReleaseCheckError,
    UnsafeInstallerError,
    UpdateDownloadError,
)
from tramatrack.application.updates import ManageUpdates
from tramatrack.domain.version import AppVersion, InvalidVersionError
from tramatrack.infrastructure.github_releases import (
    GithubReleaseSource,
    _HttpsOnly,
    open_https,
    trusted_context,
)
from tramatrack.infrastructure.update_installer import WindowsUpdateInstaller
from tramatrack.ui import updates_presenter
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.updates_presenter import (
    NOT_CHECKED,
    NOT_DOWNLOADED,
    NOT_OPENED,
    NOT_SAFE,
    UP_TO_DATE,
    UpdatesPresenter,
)

CONTENT = b"an invented installer"
DIGEST = hashlib.sha256(CONTENT).hexdigest()
PAGE = "https://github.com/juliana008/tramatrack/releases/tag/v9.0.0"
FILE = InstallerFile(
    "TramaTrack-9.0.0-instalador.exe",
    "https://github.com/x/TramaTrack-9.0.0-instalador.exe",
    DIGEST,
    len(CONTENT),
)
RELEASE = Release(AppVersion((9, 0, 0)), PAGE, FILE)


@pytest.mark.parametrize(
    ("older", "newer"),
    [
        ("0.0.1", "v0.1.0"),
        ("0.9.0", "0.10.0"),
        ("0.2.0-beta.2", "0.2.0-beta.10"),
        ("0.2.0-beta.1", "0.2.0"),
        ("0.2.0b1", "0.2.0-rc1"),
    ],
)
def test_versions_are_ordered(older: str, newer: str) -> None:
    assert AppVersion.parse(older) < AppVersion.parse(newer)


def test_a_version_is_read_with_or_without_the_tag_letter() -> None:
    assert AppVersion.parse("v0.1.0") == AppVersion.parse("0.1.0")
    assert str(AppVersion.parse("v0.2.0-beta.1")) == "0.2.0-beta.1"
    for text in ("", "latest", "1.2", "1.2.3.4x y"):
        with pytest.raises(InvalidVersionError):
            AppVersion.parse(text)


def _row(tag: str, **changes: Any) -> dict[str, Any]:
    name = f"TramaTrack-{tag[1:]}-instalador.exe"
    asset = {
        "name": name,
        "browser_download_url": f"https://github.com/x/{name}",
        "digest": f"sha256:{DIGEST}",
        "size": 21,
        "state": "uploaded",
    }
    asset.update(changes.pop("asset", {}))
    row = {
        "tag_name": tag,
        "html_url": PAGE,
        "draft": False,
        "prerelease": True,
        "assets": [asset],
    }
    return row | changes


def _answer(content: bytes) -> Callable[[Request], IO[bytes]]:
    return lambda _request: io.BytesIO(content)


def _source(*rows: object) -> GithubReleaseSource:
    return GithubReleaseSource(_answer(json.dumps(rows).encode()))


def test_test_versions_count_and_drafts_do_not() -> None:
    source = _source(
        _row("v0.2.0"),
        _row("v0.3.0", draft=True),
        _row("nightly"),
        _row("v0.4.0", assets=[]),
        _row("v0.5.0", asset={"state": "starter"}),
        _row("v0.6.0", asset={"browser_download_url": "http://github.com/x"}),
    )

    found = source.releases()

    assert [str(release.version) for release in found] == ["0.2.0"]
    assert found[0].installer.sha256 == DIGEST


@pytest.mark.parametrize("digest", [None, "", "md5:12", "sha256:12"])
def test_a_missing_digest_is_left_empty(digest: str | None) -> None:
    found = _source(_row("v0.2.0", asset={"digest": digest})).releases()

    assert found[0].installer.sha256 == ""


@pytest.mark.parametrize("content", [b"", b"<html>", b"{}x", b"[1]", b'[{"a": 1}]'])
def test_an_unexpected_answer_is_a_failed_check(content: bytes) -> None:
    with pytest.raises(ReleaseCheckError):
        GithubReleaseSource(_answer(content)).releases()


def test_being_offline_is_a_failed_check() -> None:
    def offline(_request: Request) -> IO[bytes]:
        raise URLError("offline")

    with pytest.raises(ReleaseCheckError):
        GithubReleaseSource(offline).releases()


def test_only_https_is_followed() -> None:
    with pytest.raises(OSError, match="HTTPS"):
        open_https(Request("http://github.com/x"))
    with pytest.raises(OSError, match="HTTPS"):
        _HttpsOnly().redirect_request(
            Request("https://github.com/x"),
            io.BytesIO(),
            302,
            "Found",
            {},  # type: ignore[arg-type]
            "http://example.com/x",
        )


def test_expired_authorities_are_left_out_and_sites_still_verified() -> None:
    context = trusted_context()

    assert context.verify_mode is ssl.CERT_REQUIRED
    assert context.check_hostname
    if sys.platform == "win32":
        ends = [str(about["notAfter"]) for about in context.get_ca_certs()]
        assert ends
        assert min(map(ssl.cert_time_to_seconds, ends)) > time.time() - 60


def test_the_newest_version_is_offered_only_when_newer() -> None:
    rows = (_row("v0.2.0"), _row("v0.10.0"), _row("v0.3.0"))
    installer = WindowsUpdateInstaller(_answer(b""))

    newer = ManageUpdates("0.2.0", _source(*rows), installer).newer()

    assert newer is not None
    assert str(newer.version) == "0.10.0"
    assert ManageUpdates("0.10.0", _source(*rows), installer).newer() is None
    assert ManageUpdates("0.1.0", _source(), installer).newer() is None


def test_the_installer_is_downloaded_and_checked(tmp_path: Path) -> None:
    old = tmp_path / "tramatrack-atualizacao-old"
    old.mkdir()
    percents: list[int] = []

    path = WindowsUpdateInstaller(_answer(CONTENT), tmp_path).download(
        FILE, percents.append
    )

    assert path.name == FILE.name
    assert path.read_bytes() == CONTENT
    assert percents == [100]
    assert not old.exists()


@pytest.mark.parametrize(
    ("content", "sha256", "error"),
    [
        (CONTENT, "", UnsafeInstallerError),
        (CONTENT, "0" * 64, UnsafeInstallerError),
        (CONTENT + b"x", DIGEST, UnsafeInstallerError),
        (CONTENT[:-1], DIGEST, UpdateDownloadError),
    ],
)
def test_a_file_that_is_not_the_published_one_is_deleted(
    tmp_path: Path, content: bytes, sha256: str, error: type[Exception]
) -> None:
    file = InstallerFile(FILE.name, FILE.url, sha256, FILE.size)

    with pytest.raises(error):
        WindowsUpdateInstaller(_answer(content), tmp_path).download(
            file, lambda _percent: None
        )

    assert list(tmp_path.iterdir()) == []


def test_the_checked_installer_is_opened_from_its_own_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("_PYI_ARCHIVE_FILE", "x")
    started: list[tuple[Sequence[str], Path, Mapping[str, str]]] = []
    installer = WindowsUpdateInstaller(
        can_install=True, launch=lambda *args: started.append(args)
    )
    path = tmp_path / FILE.name
    path.write_bytes(CONTENT)

    installer.open(path, FILE)

    command, folder, environment = started[0]
    assert (command, folder) == ([str(path)], tmp_path)
    assert "_PYI_ARCHIVE_FILE" not in environment
    path.write_bytes(b"changed")
    with pytest.raises(UnsafeInstallerError):
        installer.open(path, FILE)
    path.unlink()
    with pytest.raises(InstallerOpenError):
        installer.open(path, FILE)
    assert len(started) == 1


def test_the_source_code_never_opens_an_installer(tmp_path: Path) -> None:
    started: list[object] = []
    installer = WindowsUpdateInstaller(launch=lambda *args: started.append(args))
    path = tmp_path / FILE.name
    path.write_bytes(CONTENT)

    assert not installer.can_install
    with pytest.raises(InstallerOpenError):
        installer.open(path, FILE)
    assert started == []


class FakeSource:
    def __init__(self, *releases: Release) -> None:
        self.found = releases
        self.offline = False

    def releases(self) -> Sequence[Release]:
        if self.offline:
            raise ReleaseCheckError
        return self.found


class FakeInstaller:
    def __init__(self) -> None:
        self.can_install = True
        self.download_error: Exception | None = None
        self.open_error: Exception | None = None
        self.downloads = 0
        self.opened: list[Path] = []

    def download(
        self, installer: InstallerFile, on_progress: Callable[[int], None]
    ) -> Path:
        self.downloads += 1
        on_progress(50)
        if self.download_error is not None:
            raise self.download_error
        return Path(installer.name)

    def open(self, path: Path, installer: InstallerFile) -> None:
        if self.open_error is not None:
            raise self.open_error
        self.opened.append(path)


class App:
    """A window with fake updates that run at once."""

    def __init__(self, *releases: Release) -> None:
        self.source = FakeSource(*releases)
        self.installer = FakeInstaller()
        self.window = MainWindow()
        self.left: list[bool] = []
        self.pages: list[str] = []
        self.answers: list[bool] = []
        self.notice = self.window.update_notice
        self.settings = self.window.settings_page
        self.presenter = UpdatesPresenter(
            self.notice,
            self.settings,
            ManageUpdates("0.1.0", self.source, self.installer),
            self.window._import_open,
            lambda: self.left.append(True),
            self.window,
            run=lambda work: work(),
            ask_leave_import=lambda: self.answers.pop(0),
            open_page=self.pages.append,
        )


@pytest.fixture
def app(qapp: QApplication) -> App:
    return App(RELEASE)


def test_a_new_version_is_told_with_the_button(app: App) -> None:
    app.presenter.check()

    assert not app.notice.isHidden()
    assert "9.0.0" in app.notice.label.text()
    assert not app.settings.update_button.isHidden()
    assert "9.0.0" in app.settings.update_label.text()


def test_the_notice_can_be_closed_and_settings_still_offer_it(app: App) -> None:
    app.presenter.check()

    app.notice.close_button.click()

    assert app.notice.isHidden()
    assert not app.settings.update_button.isHidden()


def test_no_new_version_is_told_only_in_settings(qapp: QApplication) -> None:
    app = App()
    app.presenter.check()

    assert app.notice.isHidden()
    assert app.settings.update_label.text() == UP_TO_DATE
    assert app.settings.update_button.isHidden()


def test_a_failed_check_is_told_only_in_settings_and_tried_again(app: App) -> None:
    app.source.offline = True
    app.presenter.check()
    assert app.notice.isHidden()
    assert app.settings.update_label.text() == NOT_CHECKED

    app.source.offline = False
    app.presenter.check()

    assert not app.notice.isHidden()


def test_updating_opens_the_installer_and_leaves(app: App) -> None:
    app.presenter.check()

    app.notice.update_button.click()

    assert app.installer.opened == [Path(FILE.name)]
    assert app.left == [True]


@pytest.mark.parametrize(
    ("error", "text"),
    [(UpdateDownloadError(), NOT_DOWNLOADED), (UnsafeInstallerError(), NOT_SAFE)],
)
def test_a_failed_download_opens_nothing_and_can_be_repeated(
    app: App, error: Exception, text: str
) -> None:
    app.presenter.check()
    app.installer.download_error = error

    app.settings.update_button.click()

    assert app.settings.update_label.text() == text
    assert app.notice.label.text() == text
    assert app.installer.opened == []
    assert app.left == []
    app.installer.download_error = None
    app.settings.update_button.click()
    assert app.left == [True]


def test_the_app_stays_open_when_the_installer_does_not_open(app: App) -> None:
    app.presenter.check()
    app.installer.open_error = InstallerOpenError()

    app.notice.update_button.click()

    assert app.left == []
    assert app.notice.label.text() == NOT_OPENED


def test_an_import_in_progress_is_asked_about_first(app: App) -> None:
    app.presenter.check()
    app.window.imported_chart = ChartImage(
        np.zeros((1, 1, 3), dtype=np.uint8), ChartKind.IMAGE
    )
    app.window.show_screen(Screen.IMPORT)
    app.answers = [False, True]

    app.presenter.update()
    assert app.left == []
    assert app.installer.opened == []

    app.presenter.update()
    assert app.left == [True]
    assert app.installer.downloads == 1


def test_an_open_dialog_is_waited_for(
    app: App, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(updates_presenter, "WAIT_FOR_DIALOG_MS", 0)
    app.presenter.check()
    dialog = QDialog(app.window)
    dialog.open()

    app.presenter.update()
    QApplication.processEvents()
    assert app.left == []

    dialog.close()
    for _ in range(5):
        QApplication.processEvents()
    assert app.left == [True]
    assert app.installer.downloads == 1


def test_the_source_code_shows_the_page_of_the_version(app: App) -> None:
    app.installer.can_install = False
    app.presenter.check()

    app.notice.update_button.click()

    assert app.pages == [PAGE]
    assert app.installer.downloads == 0
    assert app.left == []


def test_the_check_does_not_hold_the_window(qapp: QApplication) -> None:
    window = MainWindow(
        updates=ManageUpdates("0.1.0", FakeSource(RELEASE), FakeInstaller())
    )
    waiting: list[Callable[[], None]] = []
    assert window.updates_presenter is not None
    window.updates_presenter._run = waiting.append

    window.check_for_updates()
    window._open_area(Screen.SETTINGS)

    assert len(waiting) == 1
    assert window.update_notice.isHidden()
    waiting[0]()
    assert not window.update_notice.isHidden()


def test_results_come_back_from_the_background(qapp: QApplication) -> None:
    window = MainWindow(
        updates=ManageUpdates("0.1.0", FakeSource(RELEASE), FakeInstaller())
    )

    window.check_for_updates()
    for _ in range(200):
        QApplication.processEvents()
        if not window.update_notice.isHidden():
            break
        updates_presenter.threading.Event().wait(0.01)

    assert not window.update_notice.isHidden()


def test_settings_show_the_installed_version(qapp: QApplication) -> None:
    page = MainWindow().settings_page

    assert page.version_label.text() == f"TramaTrack {tramatrack.__version__}"
    assert page.update_button.isHidden()
