"""Rules for the names used in a backup (RF49)."""

import re
from collections.abc import Collection
from datetime import date
from pathlib import PurePosixPath

IMPORTED_SUFFIX = re.compile(r"^(?P<base>.+) \(importado(?: (?P<number>\d+))?\)$")

FORBIDDEN_CHARACTERS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
"""Characters that some system does not accept in a file name."""

EDGES = re.compile(r"^\s+|[\s.]+$")
"""Spaces around a file name, and the final dots that Windows drops."""

RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL"}
    | {f"{port}{number}" for port in ("COM", "LPT") for number in range(1, 10)}
)
"""Names that Windows keeps for devices, with any extension."""

MAX_NAME_BYTES = 200
MAX_SUFFIX_BYTES = 20
FALLBACK_NAME = "arquivo"


def imported_name(name: str, taken: Collection[str]) -> str:
    """Return the name a project of a backup gets when it is imported.

    A free name is kept. If "Rosa" is taken, the project becomes
    "Rosa (importado)", then "Rosa (importado 2)" and so on.

    Args:
        name: Name of the project in the backup.
        taken: Names already used by other projects.

    Returns:
        The first free name.
    """
    if name not in taken:
        return name
    match = IMPORTED_SUFFIX.match(name)
    base = match.group("base") if match else name
    candidate = f"{base} (importado)"
    number = 2
    while candidate in taken:
        candidate = f"{base} (importado {number})"
        number += 1
    return candidate


def safe_file_name(name: str) -> str:
    """Return a file name that every system accepts, close to the given one.

    Args:
        name: Any text.

    Returns:
        A name with no folders, forbidden characters or reserved words. A
        name that is already safe is returned unchanged.
    """
    text = name.encode("utf-8", "replace").decode("utf-8")
    text = EDGES.sub("", FORBIDDEN_CHARACTERS.sub("_", text)) or FALLBACK_NAME
    if text.split(".")[0].strip().upper() in RESERVED_NAMES:
        text = f"_{text}"
    if len(text.encode()) <= MAX_NAME_BYTES:
        return text
    suffix = PurePosixPath(text).suffix
    if len(suffix.encode()) > MAX_SUFFIX_BYTES:
        suffix = ""
    room = MAX_NAME_BYTES - len(suffix.encode())
    stem = text.removesuffix(suffix).encode()[:room].decode("utf-8", "ignore")
    return EDGES.sub("", stem + suffix)


def is_safe_file_name(name: str) -> bool:
    """Tell whether a file name can be used as it is.

    Args:
        name: Name to check.

    Returns:
        False for names with folders, forbidden characters or reserved words.
    """
    return safe_file_name(name) == name


def backup_file_name(label: str, day: date) -> str:
    """Return the name suggested for a backup file.

    Args:
        label: Name of the project, or "tudo" for every project.
        day: Day of the backup.

    Returns:
        For example "TramaTrack - Rosa - 2026-12-24.zip".
    """
    return f"TramaTrack - {safe_file_name(label)} - {day.isoformat()}.zip"
