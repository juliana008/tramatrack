"""Embroidery projects and the rules for their names (RF01)."""

import re
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

COPY_SUFFIX = re.compile(r"^(?P<base>.+) \(cópia(?: (?P<number>\d+))?\)$")


class InvalidProjectNameError(ValueError):
    """The project name is empty or made only of spaces."""


@dataclass(frozen=True)
class Project:
    """A chart the person is stitching.

    Attributes:
        id: Identifier of the project in the database.
        name: Name shown to the person. Two projects may share a name.
        created_at: When the project was created.
        trashed_at: When the project went to the trash, or None.
        folder_id: Identifier of the folder the project is in, or None when
            it is in no folder ("Sem pasta").
        last_accessed_at: When the project was last opened, or None if it
            never was.
    """

    id: int
    name: str
    created_at: datetime
    trashed_at: datetime | None = None
    folder_id: int | None = None
    last_accessed_at: datetime | None = None

    @property
    def last_access(self) -> datetime:
        """When the project was last opened; creation counts until then."""
        return (
            self.created_at if self.last_accessed_at is None else self.last_accessed_at
        )

    @property
    def in_trash(self) -> bool:
        """Whether the project is in the trash."""
        return self.trashed_at is not None


def clean_name(name: str) -> str:
    """Return a project name without spaces around it.

    Args:
        name: Name typed by the person.

    Returns:
        The name without leading and trailing whitespace.

    Raises:
        InvalidProjectNameError: If nothing is left after removing the spaces.
    """
    cleaned = name.strip()
    if not cleaned:
        msg = "project name must not be empty"
        raise InvalidProjectNameError(msg)
    return cleaned


def copy_name(name: str, taken: Collection[str]) -> str:
    """Return the name of a duplicate of a project.

    The copy of "Enfeite" is "Enfeite (cópia)". If that name is taken, the
    copy becomes "Enfeite (cópia 2)", then "Enfeite (cópia 3)" and so on.
    Duplicating a copy counts from the original name, so the copy of
    "Enfeite (cópia)" is "Enfeite (cópia 2)" and not "Enfeite (cópia) (cópia)".

    Args:
        name: Name of the project being duplicated.
        taken: Names already used by other projects.

    Returns:
        The first free name for the copy.
    """
    match = COPY_SUFFIX.match(name)
    base = match.group("base") if match else name
    candidate = f"{base} (cópia)"
    number = 2
    while candidate in taken:
        candidate = f"{base} (cópia {number})"
        number += 1
    return candidate
