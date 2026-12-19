"""Folders that group projects (RF02)."""

from collections.abc import Iterable
from dataclasses import dataclass


class InvalidFolderNameError(ValueError):
    """The folder name is empty or made only of spaces."""


class DuplicateFolderNameError(ValueError):
    """Another folder already has this name."""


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


def same_folder_name(first: str, second: str) -> bool:
    """Tell whether two folder names count as the same name.

    Names are compared without the spaces around them and without telling
    upper and lower case apart, so "Natal" and " natal " are the same.

    Args:
        first: One folder name.
        second: Another folder name.

    Returns:
        True when the names count as the same.
    """
    return first.strip().casefold() == second.strip().casefold()


def check_folder_name_free(name: str, taken: Iterable[str]) -> None:
    """Make sure no other folder has a name.

    Args:
        name: Name of the folder being created or renamed.
        taken: Names of the other folders.

    Raises:
        DuplicateFolderNameError: If one of the taken names is the same.
    """
    if any(same_folder_name(name, other) for other in taken):
        msg = f"a folder named {name!r} already exists"
        raise DuplicateFolderNameError(msg)
