import build_installer

import tramatrack


def test_the_app_and_its_installer_have_the_same_version() -> None:
    pyproject = build_installer.ROOT / "pyproject.toml"

    assert tramatrack.__version__ == build_installer.read_version(pyproject)
