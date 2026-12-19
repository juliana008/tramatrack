"""Folders that group projects (RF02)."""

from dataclasses import dataclass


class InvalidFolderNameError(ValueError):
    """The folder name is empty or made only of spaces."""


@dataclass(frozen=True)
class Folder:
    """A group of projects chosen by the person, such as "Natal".

    A project is in at most one folder. A project without a folder is shown
    under "Sem pasta" when it is moved.

    Attributes:
        id: Identifier of the folder in the database.
        name: Name shown to the person.
        position: Place of the folder in the list; lower numbers come first.
    """

    id: int
    name: str
    position: int


def clean_folder_name(name: str) -> str:
    """Return a folder name without spaces around it.

    Args:
        name: Name typed by the person.

    Returns:
        The name without leading and trailing whitespace.

    Raises:
        InvalidFolderNameError: If nothing is left after removing the spaces.
    """
    cleaned = name.strip()
    if not cleaned:
        msg = "folder name must not be empty"
        raise InvalidFolderNameError(msg)
    return cleaned
