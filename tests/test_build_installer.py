import re
from pathlib import Path

import build_installer
import pytest
from PIL import Image

import tramatrack.__main__
from tramatrack.ui.logo import ICON_SIZES


def installer_script() -> str:
    return build_installer.SCRIPT.read_text(encoding="utf-8")


def script_lines() -> list[str]:
    return [
        line
        for line in installer_script().splitlines()
        if line and not line.startswith(";")
    ]


def test_icon_holds_every_size(qapp, tmp_path):
    path = tmp_path / "build" / "app.ico"

    build_installer.write_icon(path)

    with Image.open(path) as icon:
        assert icon.info["sizes"] == {(size, size) for size in ICON_SIZES}


def test_application_is_built_in_one_folder_without_console():
    command = build_installer.pyinstaller_command()

    assert "--onedir" in command
    assert "--windowed" in command


def test_layout_add_on_is_left_out_of_the_application(tmp_path):
    for folder in ("layout", "mupdf-devel", "kept"):
        (tmp_path / "_internal" / "pymupdf" / folder).mkdir(parents=True)

    build_installer.remove_unused(tmp_path)

    left = [path.name for path in (tmp_path / "_internal" / "pymupdf").iterdir()]
    assert left == ["kept"]


def test_installer_gets_the_project_version():
    version = build_installer.read_version(build_installer.ROOT / "pyproject.toml")

    command = build_installer.installer_command(Path("ISCC.exe"), version)

    assert f"/DAppVersion={version}" in command


def test_compiler_is_taken_from_the_environment(tmp_path):
    compiler = tmp_path / "ISCC.exe"
    compiler.touch()

    assert build_installer.find_compiler({"ISCC": str(compiler)}) == compiler


def test_missing_compiler_is_reported(monkeypatch):
    monkeypatch.setattr(build_installer.shutil, "which", lambda name: None)

    with pytest.raises(FileNotFoundError, match="Inno Setup"):
        build_installer.find_compiler({})


def test_shortcuts_use_the_application_id_of_the_application():
    source = Path(tramatrack.__main__.__file__).read_text(encoding="utf-8")
    app_id = re.search(r'ExplicitAppUserModelID\("([^"]+)"\)', source)

    assert app_id is not None
    assert f'#define AppUserModelId "{app_id.group(1)}"' in installer_script()
    shortcuts = [line for line in script_lines() if line.startswith('Name: "{auto')]
    assert len(shortcuts) == 2
    assert all('AppUserModelID: "{#AppUserModelId}"' in line for line in shortcuts)


def test_uninstalling_never_deletes_user_data():
    text = "\n".join(script_lines())

    assert "[UninstallDelete]" not in text
    assert "localappdata" not in text.lower()
    assert "userappdata" not in text.lower()


def test_installer_is_in_portuguese_and_needs_no_administrator():
    text = installer_script()

    assert "BrazilianPortuguese.isl" in text
    assert "PrivilegesRequired=lowest" in text
