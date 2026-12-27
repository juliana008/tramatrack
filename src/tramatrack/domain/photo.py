"""Photos of the finished or ongoing embroidery of a project."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import PurePath

PHOTO_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png"})
"""File types a photo may have."""


@dataclass(frozen=True)
class Photo:
    """A photo kept for a project.

    Attributes:
        id: Identifier of the photo.
        project_id: Project it belongs to.
        name: Name of the copy in the data folder, without folders.
        added_at: When it was added.
    """

    id: int
    project_id: int
    name: str
    added_at: datetime


def is_photo_name(name: str) -> bool:
    """Tell whether a file name has the type of a photo.

    Args:
        name: Name of the file.

    Returns:
        True for JPG and PNG names.
    """
    return PurePath(name).suffix.lower() in PHOTO_EXTENSIONS
