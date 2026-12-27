"""Thread catalogs that come inside the installed app (ADR 004).

The file is written while the installer is built and never lives in the
repository, so an app that runs from the source code has none.

The installer deletes the libraries of the earlier version, the file included.
Before that it copies the file to a folder beside the program, so that a new
version built without some catalog does not take it from the person. Later
versions must keep reading this format.
"""

import json
import sys
from collections.abc import Sequence
from pathlib import Path

from tramatrack.application.ports import ThreadRepository
from tramatrack.domain.threads import InvalidThreadError, Thread, code_order

FOLDER = "catalogs"
"""Folder of the file inside the data of the installed app."""
FILE_NAME = "bundled-threads.json"


def bundled_threads_path() -> Path | None:
    """Return where the installed app keeps the catalogs it came with.

    Returns:
        The path, or None when the app runs from the source code.
    """
    # Set by PyInstaller only.
    root = getattr(sys, "_MEIPASS", None)
    return None if root is None else Path(root) / FOLDER / FILE_NAME


def kept_threads_path() -> Path | None:
    """Return where the installer kept the catalogs of the earlier version.

    Returns:
        The path, or None when the app runs from the source code.
    """
    root = getattr(sys, "_MEIPASS", None)
    # The libraries are in a folder of their own inside the program folder.
    return None if root is None else Path(root).parent / FOLDER / FILE_NAME


def read_installed_threads() -> list[Thread]:
    """Read the catalogs of the installed app.

    Returns:
        The threads the app came with and, for the brands it came without,
        the ones of the earlier version. Empty from the source code.
    """
    bundled = read_threads(bundled_threads_path())
    brands = {thread.brand for thread in bundled}
    kept = read_threads(kept_threads_path())
    return bundled + [thread for thread in kept if thread.brand not in brands]


def write_threads(path: Path, threads: Sequence[Thread]) -> None:
    """Write the file that goes inside the installed app.

    Args:
        path: Where to write it. The folder is created.
        threads: The threads of every catalog.
    """
    rows = [
        [t.brand, t.code, list(t.rgb), t.solid, t.color_name, list(t.dmc)]
        for t in threads
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


def read_threads(path: Path | None) -> list[Thread]:
    """Read the catalogs the app came with.

    Args:
        path: The file, or None when there is none.

    Returns:
        The threads. Empty without a file or when it is damaged: the app then
        works as if it came without catalogs.
    """
    if path is None:
        return []
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [
            Thread(
                brand,
                code,
                (red, green, blue),
                solid=solid,
                color_name=color_name,
                dmc=tuple(dmc),
            )
            for brand, code, (red, green, blue), solid, color_name, dmc in rows
        ]
    except (OSError, ValueError, TypeError, AttributeError, InvalidThreadError):
        return []


class BundledThreadRepository:
    """Implements ThreadRepository with the catalogs the app came with.

    They are never copied to the database: a brand the person imported takes
    their place, and a new version of the app can bring better ones.
    """

    def __init__(self, saved: ThreadRepository, bundled: Sequence[Thread]) -> None:
        """Put the bundled catalogs behind the imported ones.

        Args:
            saved: The catalogs the person imported.
            bundled: The threads the app came with.
        """
        self._saved = saved
        self._bundled = tuple(bundled)

    def replace_brands(self, threads: Sequence[Thread]) -> None:
        """Save a catalog in the place of the current one of the same brands.

        Args:
            threads: The threads, each brand and code only once.
        """
        self._saved.replace_brands(threads)

    def list(self) -> list[Thread]:
        """Return the threads of each brand, ordered by brand and code.

        The imported catalog of a brand replaces the bundled one as a whole.
        """
        saved = self._saved.list()
        imported = {thread.brand for thread in saved}
        others = [thread for thread in self._bundled if thread.brand not in imported]
        return sorted(
            [*saved, *others], key=lambda item: (item.brand, code_order(item.code))
        )
