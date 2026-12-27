"""Photos of each project in the user's data folder (ADR 002)."""

import shutil
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from pathlib import Path

from PIL import Image

from tramatrack.application.ports import BackupFile, UnreadablePhotoError
from tramatrack.domain.backup import safe_file_name
from tramatrack.domain.photo import is_photo_name
from tramatrack.infrastructure.data_folder import DataFolder
from tramatrack.infrastructure.project_files import adding_files, free_path, opener

# Some cameras and phones save JPG files that Pillow calls MPO.
PHOTO_FORMATS = frozenset({"JPEG", "MPO", "PNG"})


class ProjectPhotoFiles:
    """PhotoFiles on the fotos/<project id> folders of the data folder."""

    def __init__(self, data_folder: DataFolder) -> None:
        """Use a data folder.

        Args:
            data_folder: Folder that holds the projects' photo folders.
        """
        self._data_folder = data_folder

    def add(self, project_id: int, source: Path) -> str:
        """Copy a JPG or PNG photo into the folder of a project.

        The original stays where it is. A name already taken gets a number.

        Args:
            project_id: Project that owns the copy.
            source: The file chosen by the person.

        Returns:
            The name of the copy.

        Raises:
            UnreadablePhotoError: If the file is not a whole JPG or PNG image.
            OSError: If it cannot be copied.
        """
        _check_image(source)
        folder = self._data_folder.project_photo_path(project_id)
        folder.mkdir(parents=True, exist_ok=True)
        target = free_path(folder, safe_file_name(source.name))
        try:
            shutil.copy2(source, target)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return target.name

    def path(self, project_id: int, name: str) -> Path:
        """Return where the copy of a photo is."""
        return self._data_folder.project_photo_path(project_id) / name

    def file(self, project_id: int, name: str) -> BackupFile | None:
        """Return the copy of a photo to read it, or None when it is not there."""
        path = self.path(project_id, name)
        return BackupFile(name, opener(path)) if path.is_file() else None

    def remove_file(self, project_id: int, name: str) -> None:
        """Delete the copy of one photo, if it is there."""
        self.path(project_id, name).unlink(missing_ok=True)

    def remove(self, project_id: int) -> None:
        """Delete every photo of a project, if there are any."""
        folder = self._data_folder.project_photo_path(project_id)
        if folder.is_dir():
            shutil.rmtree(folder)

    def adding(
        self,
    ) -> AbstractContextManager[Callable[[int, Sequence[BackupFile]], list[str]]]:
        """Keep photos of a backup only if the whole with block succeeds."""
        return adding_files(self._data_folder.project_photo_path)


def _check_image(source: Path) -> None:
    if not is_photo_name(source.name):
        msg = f"not a JPG or PNG name: {source.name}"
        raise UnreadablePhotoError(msg)
    try:
        with Image.open(source) as image:
            if image.format not in PHOTO_FORMATS:
                msg = f"not a JPG or PNG image: {source.name}"
                raise UnreadablePhotoError(msg)
            image.load()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        msg = f"cannot read photo {source.name}"
        raise UnreadablePhotoError(msg) from error
