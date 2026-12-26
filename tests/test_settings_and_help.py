from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from tramatrack.application.settings import ManageSettings, TextSize
from tramatrack.infrastructure.sqlite_database import Database
from tramatrack.infrastructure.sqlite_settings_repository import (
    SqliteSettingsRepository,
)
from tramatrack.ui.main_window import MainWindow
from tramatrack.ui.screens import Screen
from tramatrack.ui.welcome_dialog import WelcomeDialog


@pytest.fixture
def database(tmp_path: Path) -> Iterator[Database]:
    with Database.open(tmp_path / "tramatrack.db") as database:
        yield database


@pytest.fixture
def settings(database: Database) -> ManageSettings:
    return ManageSettings(SqliteSettingsRepository(database))


def test_the_text_size_is_applied_and_remembered(
    qapp: QApplication, settings: ManageSettings
) -> None:
    window = MainWindow(settings=settings)

    window.settings_page.size_buttons[TextSize.LARGER].click()

    assert "font-size: 18px" in window.styleSheet()
    again = MainWindow(settings=settings)
    assert again.settings_page.size_buttons[TextSize.LARGER].isChecked()
    assert again.styleSheet() == window.styleSheet()


def test_settings_show_where_the_projects_are(
    qapp: QApplication, tmp_path: Path
) -> None:
    window = MainWindow(data_folder=tmp_path)

    assert window.settings_page.folder_label.text() == str(tmp_path)
    assert window.settings_page.open_folder_button.isEnabled()


def test_the_explanation_appears_only_the_first_time(
    qapp: QApplication, settings: ManageSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    shown: list[WelcomeDialog] = []

    def close(dialog: WelcomeDialog) -> int:
        shown.append(dialog)
        return QDialog.DialogCode.Rejected.value

    monkeypatch.setattr(WelcomeDialog, "exec", close)

    MainWindow(settings=settings).welcome_on_first_run()
    window = MainWindow(settings=settings)
    window.welcome_on_first_run()
    assert len(shown) == 1
    assert not shown[0].example.pixmap().isNull()

    window.help_page.welcome_button.click()
    assert len(shown) == 2


def test_the_explanation_can_start_an_import(
    qapp: QApplication, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        WelcomeDialog, "exec", lambda _self: QDialog.DialogCode.Accepted.value
    )
    window = MainWindow()

    window.show_welcome()

    assert window.current_screen is Screen.IMPORT


def test_help_lists_the_shortcuts_and_the_license(qapp: QApplication) -> None:
    window = MainWindow()

    texts = " ".join(label.text() for label in window.help_page.findChildren(QLabel))

    assert "Ctrl + Z / Ctrl + Y" in texts
    assert "AGPL-3.0-or-later" in texts


def test_symbols_of_the_samples_are_off_until_chosen(
    qapp: QApplication, settings: ManageSettings
) -> None:
    window = MainWindow(settings=settings)
    assert settings.swatch_symbols() is None
    assert not window.settings_page.symbols_switch.isChecked()

    window.settings_page.symbols_switch.click()

    assert settings.swatch_symbols() is True
    assert MainWindow(settings=settings).settings_page.symbols_switch.isChecked()
    window.settings_page.symbols_switch.click()
    assert settings.swatch_symbols() is False


@pytest.mark.parametrize("answer", [True, False])
def test_the_symbols_are_asked_only_once(
    qapp: QApplication,
    settings: ManageSettings,
    monkeypatch: pytest.MonkeyPatch,
    answer: bool,
) -> None:
    asked: list[bool] = []

    def ask(window: MainWindow) -> bool:
        asked.append(answer)
        return answer

    monkeypatch.setattr(MainWindow, "_ask_swatch_symbols", ask)
    window = MainWindow(settings=settings)

    assert window._swatch_symbols() is answer
    assert window._swatch_symbols() is answer
    assert MainWindow(settings=settings)._swatch_symbols() is answer
    assert len(asked) == 1
    assert window.settings_page.symbols_switch.isChecked() is answer
