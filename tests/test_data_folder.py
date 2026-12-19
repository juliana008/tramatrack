from pathlib import Path

import pytest

from tramatrack.infrastructure.data_folder import DataFolder


def test_default_folder_is_outside_the_repository() -> None:
    repository = Path(__file__).resolve().parents[1]
    root = DataFolder.default().root

    assert root.name == "TramaTrack"
    assert not root.resolve().is_relative_to(repository)


def test_database_lives_in_the_root(tmp_path: Path) -> None:
    folder = DataFolder(tmp_path)

    assert folder.database_path == tmp_path / "tramatrack.db"


def test_project_chart_dir_is_created_under_graficos(tmp_path: Path) -> None:
    folder = DataFolder(tmp_path)

    project_chart_dir = folder.project_chart_dir(7)

    assert project_chart_dir == tmp_path / "graficos" / "7"
    assert project_chart_dir.is_dir()
    assert folder.project_chart_dir(7) == project_chart_dir


def test_project_chart_path_does_not_create_the_folder(tmp_path: Path) -> None:
    path = DataFolder(tmp_path).project_chart_path(7)

    assert path == tmp_path / "graficos" / "7"
    assert not path.exists()


@pytest.mark.parametrize("project_id", [0, -1, True])
def test_project_chart_dir_rejects_invalid_ids(tmp_path: Path, project_id: int) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        DataFolder(tmp_path).project_chart_dir(project_id)

    assert not (tmp_path / "graficos").exists()
