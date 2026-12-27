"""Use cases for the photos of the projects and the gallery."""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from tramatrack.application.ports import (
    PhotoFiles,
    PhotoRepository,
    ProjectRepository,
    UnreadablePhotoError,
)
from tramatrack.application.projects import (
    ProjectInTrashError,
    ProjectNotFoundError,
    utc_now,
)
from tramatrack.domain.photo import Photo


@dataclass(frozen=True)
class GalleryPhoto:
    """What the gallery shows of a photo.

    Attributes:
        photo: The photo.
        project_name: Name of its project.
        path: The copy in the data folder.
    """

    photo: Photo
    project_name: str
    path: Path


@dataclass(frozen=True)
class AddedPhotos:
    """What happened to the files the person chose.

    Attributes:
        photos: The photos added.
        failed: Names of the files that could not be added.
    """

    photos: tuple[Photo, ...]
    failed: tuple[str, ...]


class ManagePhotos:
    """Add, list and remove photos of projects."""

    def __init__(
        self,
        projects: ProjectRepository,
        photos: PhotoRepository,
        files: PhotoFiles,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        """Build the use cases.

        Args:
            projects: Where projects are saved.
            photos: Where the photos of each project are recorded.
            files: Local copies of the photos.
            clock: Source of the current moment.
        """
        self._projects = projects
        self._photos = photos
        self._files = files
        self._clock = clock

    def add(self, project_id: int, sources: Sequence[Path]) -> AddedPhotos:
        """Copy photos into the data folder and record them.

        The original files are left where they are.

        Args:
            project_id: Project that gets the photos.
            sources: The files chosen by the person.

        Returns:
            The photos added and the files that could not be.

        Raises:
            ProjectNotFoundError: If the project does not exist.
            ProjectInTrashError: If the project is in the trash.
        """
        project = self._projects.get(project_id)
        if project is None:
            msg = f"no project with id {project_id}"
            raise ProjectNotFoundError(msg)
        if project.in_trash:
            msg = f"project {project_id} is in the trash"
            raise ProjectInTrashError(msg)
        added: list[Photo] = []
        failed: list[str] = []
        for source in sources:
            try:
                name = self._files.add(project_id, source)
            except (OSError, UnreadablePhotoError):
                failed.append(source.name)
                continue
            try:
                added.append(self._photos.add(project_id, name, self._clock()))
            except BaseException:
                self._files.remove_file(project_id, name)
                raise
        return AddedPhotos(tuple(added), tuple(failed))

    def gallery(self, only: Collection[int] = ()) -> list[GalleryPhoto]:
        """List the photos of the projects outside the trash, newest first.

        Args:
            only: Identifiers of the projects to keep. Empty keeps all.

        Returns:
            The photos.
        """
        names = {p.id: p.name for p in self._projects.list_outside_trash()}
        return [
            GalleryPhoto(
                photo,
                names[photo.project_id],
                self._files.path(photo.project_id, photo.name),
            )
            for photo in self._photos.all()
            if photo.project_id in names and (not only or photo.project_id in only)
        ]

    def remove(self, photo_id: int) -> None:
        """Delete a photo and its copy. The original file is never touched.

        A photo that no longer exists is ignored.

        Args:
            photo_id: Identifier of the photo.

        Raises:
            OSError: If the copy cannot be deleted; the photo stays.
        """
        photo = self._photos.get(photo_id)
        if photo is None:
            return
        self._files.remove_file(photo.project_id, photo.name)
        self._photos.remove(photo_id)
