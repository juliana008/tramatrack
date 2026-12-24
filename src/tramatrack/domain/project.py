"""Embroidery projects and the rules for their names (RF01)."""

import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from tramatrack.domain.fabric_setup import FabricSetup

COPY_SUFFIX = re.compile(r"^(?P<base>.+) \(cópia(?: (?P<number>\d+))?\)$")


TRASH_DAYS = 30
"""How many days a project stays in the trash before it is deleted (RF50)."""


class InvalidProjectNameError(ValueError):
    """The project name is empty or made only of spaces."""


class ProjectStatus(StrEnum):
    """Situation of a project, as the person sets it (RF04)."""

    IN_PROGRESS = "in_progress"
    PAUSED = "paused"
    COMPLETED = "completed"


@dataclass(frozen=True)
class DesignerCredit:
    """Who designed a chart and where it came from (RNF04).

    Attributes:
        name: Name of the designer, or empty when not informed.
        source: Where the chart was found (shop, site, book), or empty.
    """

    name: str = ""
    source: str = ""

    @property
    def is_empty(self) -> bool:
        """Whether neither the name nor the source is informed."""
        return not (self.name or self.source)


def clean_credit(name: str, source: str) -> DesignerCredit:
    """Return a designer credit without spaces around its texts.

    Args:
        name: Designer name typed by the person. May be empty.
        source: Source typed by the person. May be empty.

    Returns:
        The credit with both texts stripped.
    """
    return DesignerCredit(name.strip(), source.strip())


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
        status: Situation stored for the project. Defaults to in progress.
        designer: Credit of the chart designer. Empty when not informed.
        fabric_setup: Fabric and strands chosen for the project, or None for
            a project that never had them and follows the default.
    """

    id: int
    name: str
    created_at: datetime
    trashed_at: datetime | None = None
    folder_id: int | None = None
    last_accessed_at: datetime | None = None
    status: ProjectStatus = ProjectStatus.IN_PROGRESS
    designer: DesignerCredit = DesignerCredit()
    fabric_setup: FabricSetup | None = None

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


def days_in_trash(trashed_at: datetime, now: datetime) -> int:
    """Return how many full days a project has been in the trash.

    Args:
        trashed_at: When the project went to the trash.
        now: The current moment.

    Returns:
        Zero during the first 24 hours; never negative.
    """
    return max(0, (now - trashed_at).days)


def trash_expired(trashed_at: datetime, now: datetime) -> bool:
    """Tell whether a project has been in the trash long enough to be deleted.

    Args:
        trashed_at: When the project went to the trash.
        now: The current moment.

    Returns:
        True once TRASH_DAYS full days have passed.
    """
    return now - trashed_at >= timedelta(days=TRASH_DAYS)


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


def fold_text(text: str) -> str:
    """Return text in lower case and without accents, for searching.

    Args:
        text: Any text.

    Returns:
        The text so that "Crânio" and "cranio" become equal.
    """
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def matches_search(query: str, *texts: str) -> bool:
    """Tell whether a search matches any of the given texts.

    The search ignores case, accents and spaces around it. An empty search
    matches everything.

    Args:
        query: What the person typed.
        texts: Texts to look in, such as the project name and its folder name.

    Returns:
        True if the query is part of at least one text.
    """
    wanted = fold_text(query.strip())
    return any(wanted in fold_text(text) for text in texts)
