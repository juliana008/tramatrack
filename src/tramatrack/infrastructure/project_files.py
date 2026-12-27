"""Chart files of each project in the user's data folder (ADR 002)."""

import shutil
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import IO

from tramatrack.application.ports import BackupFile
from tramatrack.domain.backup import is_safe_file_name
from tramatrack.infrastructure.data_folder import DataFolder


class ProjectChartFiles:
    """ProjectFiles on the graficos/<project id> folders of the data folder."""

    def __init__(self, data_folder: DataFolder) -> None:
        """Use a data folder.

        Args:
            data_folder: Folder that holds the projects' chart folders.
        """
        self._data_folder = data_folder

    def copy(self, source_id: int, target_id: int) -> None:
        """Copy the chart files of one project to another.

        Nothing is created when the source project has no chart folder.

        Args:
            source_id: Project whose files are copied.
            target_id: Project that receives the copies.
        """
        source = self._data_folder.project_chart_path(source_id)
        target = self._data_folder.project_chart_path(target_id)
        if source.is_dir():
            shutil.copytree(source, target, dirs_exist_ok=True)

    def store(self, project_id: int, source: Path) -> Path:
        """Keep a copy of a chart file in the folder of a project.

        The original stays where it is. A name already taken gets a number,
        as in "grafico (2).png".

        Args:
            project_id: Project that owns the copy.
            source: The file chosen by the person.

        Returns:
            Where the copy is.
        """
        folder = self._data_folder.project_chart_dir(project_id)
        target = free_path(folder, source.name)
        shutil.copy2(source, target)
        return target

    def remove(self, project_id: int) -> None:
        """Delete the chart files of a project, if there are any.

        Args:
            project_id: Project whose files are deleted.
        """
        folder = self._data_folder.project_chart_path(project_id)
        if folder.is_dir():
            shutil.rmtree(folder)

    def list(self, project_id: int) -> list[BackupFile]:
        """Return the chart files of a project, by name.

        Args:
            project_id: Project that owns the files.

        Returns:
            The files; empty when the project has none.
        """
        folder = self._data_folder.project_chart_path(project_id)
        if not folder.is_dir():
            return []
        return [
            BackupFile(path.name, opener(path))
            for path in sorted(folder.iterdir())
            if path.is_file()
        ]

    @contextmanager
    def adding(self) -> Iterator[Callable[[int, Sequence[BackupFile]], None]]:
        """Keep files of a backup only if the whole with block succeeds.

        Yields:
            A function that saves the files of a new project. Files already
            there are neither replaced nor deleted.
        """
        with adding_files(self._data_folder.project_chart_path) as add:

            def add_charts(project_id: int, files: Sequence[BackupFile]) -> None:
                add(project_id, files)

            yield add_charts


@contextmanager
def adding_files(
    folder_of: Callable[[int], Path],
) -> Iterator[Callable[[int, Sequence[BackupFile]], list[str]]]:
    """Save files in project folders only if the whole with block succeeds.

    Args:
        folder_of: Gives the folder of a project.

    Yields:
        A function that saves the files of a project and returns the names they
        got. Files already there are neither replaced nor deleted.
    """
    created: list[Path] = []

    def add(project_id: int, files: Sequence[BackupFile]) -> list[str]:
        names = []
        for file in files:
            if not is_safe_file_name(file.name):
                msg = f"unsafe file name: {file.name!r}"
                raise ValueError(msg)
            folder = folder_of(project_id)
            if not folder.exists():
                folder.mkdir(parents=True)
                created.append(folder)
            path = free_path(folder, file.name)
            with file.open() as source, path.open("xb") as target:
                created.append(path)
                shutil.copyfileobj(source, target)
            names.append(path.name)
        return names

    try:
        yield add
    except BaseException:
        for path in reversed(created):
            with suppress(OSError):
                path.rmdir() if path.is_dir() else path.unlink()
        raise


def opener(path: Path) -> Callable[[], IO[bytes]]:
    """Return a function that opens a file to read its bytes."""
    return lambda: path.open("rb")


def free_path(folder: Path, name: str) -> Path:
    """Return where to save a file, numbered as in "grafico (2).png" if taken."""
    path = folder / name
    stem, suffix = path.stem, path.suffix
    number = 2
    while path.exists():
        path = folder / f"{stem} ({number}){suffix}"
        number += 1
    return path
