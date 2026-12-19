from pathlib import Path

from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import ProjectChartFiles


def test_copy_copies_nested_files(tmp_path: Path) -> None:
    folder = DataFolder(tmp_path)
    source = folder.project_chart_dir(1)
    (source / "paginas").mkdir()
    (source / "paginas" / "1.bin").write_bytes(b"synthetic chart")

    ProjectChartFiles(folder).copy(1, 2)

    copied = folder.project_chart_path(2) / "paginas" / "1.bin"
    assert copied.read_bytes() == b"synthetic chart"


def test_copy_without_source_files_creates_nothing(tmp_path: Path) -> None:
    folder = DataFolder(tmp_path)

    ProjectChartFiles(folder).copy(1, 2)

    assert not folder.project_chart_path(2).exists()


def test_remove_deletes_the_project_folder(tmp_path: Path) -> None:
    folder = DataFolder(tmp_path)
    (folder.project_chart_dir(3) / "1.bin").write_bytes(b"synthetic chart")
    kept = folder.project_chart_dir(4)

    ProjectChartFiles(folder).remove(3)

    assert not folder.project_chart_path(3).exists()
    assert kept.is_dir()


def test_remove_without_files_does_nothing(tmp_path: Path) -> None:
    ProjectChartFiles(DataFolder(tmp_path)).remove(5)

    assert not (tmp_path / "graficos").exists()


def test_store_copies_the_file_and_keeps_the_original(tmp_path: Path) -> None:
    original = tmp_path / "grafico.png"
    original.write_bytes(b"synthetic chart")
    folder = DataFolder(tmp_path / "data")

    stored = ProjectChartFiles(folder).store(5, original)

    assert stored == folder.project_chart_path(5) / "grafico.png"
    assert stored.read_bytes() == b"synthetic chart"
    assert original.exists()


def test_store_does_not_overwrite_a_file_with_the_same_name(tmp_path: Path) -> None:
    original = tmp_path / "grafico.png"
    original.write_bytes(b"second")
    folder = DataFolder(tmp_path / "data")
    (folder.project_chart_dir(5) / "grafico.png").write_bytes(b"first")

    stored = ProjectChartFiles(folder).store(5, original)

    assert stored.name == "grafico (2).png"
    assert (folder.project_chart_path(5) / "grafico.png").read_bytes() == b"first"
