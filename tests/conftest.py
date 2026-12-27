import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    return QApplication([])


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the check for new versions away from the network."""

    def offline(*_handlers: object) -> None:
        raise OSError("Tests do not use the network")

    monkeypatch.setattr(
        "tramatrack.infrastructure.github_releases.build_opener", offline
    )
