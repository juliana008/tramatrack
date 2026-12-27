"""Backups as .zip files (RF49).

Layout, with projects numbered from 1:

    backup.json                      format, version and number of projects
    estoque.json                     skeins the person has (version 2 on)
    projetos/<n>/projeto.json        everything saved about the project
    projetos/<n>/arquivos/<name>     original chart files
    projetos/<n>/fotos/<name>        photos (version 4 on)

A backup is read as untrusted data: every entry must be one the layout expects,
with a plain file name, and nothing is extracted to a path taken from the file.
"""

import json
import os
import tempfile
import time
import zipfile
import zlib
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from tramatrack.application.ports import (
    BackupContents,
    BackupFile,
    BackupPhoto,
    BackupTooNewError,
    InvalidBackupError,
    ProjectBackup,
)
from tramatrack.domain.backup import is_safe_file_name, safe_file_name
from tramatrack.domain.colors import HalfStitch
from tramatrack.domain.fabric_setup import MAX_STRANDS, MIN_STRANDS, FabricSetup
from tramatrack.domain.grid import Grid, Point
from tramatrack.domain.photo import is_photo_name
from tramatrack.domain.project import DesignerCredit, ProjectStatus, clean_name
from tramatrack.domain.session import EmbroiderySession
from tramatrack.domain.stash import MAX_SKEINS, MAX_STARTED, Stash, Stock
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.threads import ThreadKey, thread_key
from tramatrack.domain.view_state import DEFAULT_FABRIC, ViewState

FORMAT = "tramatrack-backup"
VERSION = 4
"""Newest layout. Raise it when an older application cannot read it.

A backup without photos, skeins or started skeins is still written as version 1,
one without photos or started skeins as version 2, and one without photos as
version 3.
"""

MANIFEST = "backup.json"
STASH = "estoque.json"
MAX_STASH_BYTES = 4 * 1024**2
MAX_STASH_COLORS = 20_000

MAX_PROJECTS = 10_000
MAX_PHOTOS = 10_000
"""Most photos of one project."""
MAX_FILES = 1_000
"""Most chart files in one project."""
MAX_MANIFEST_BYTES = 64 * 1024
MAX_PROJECT_BYTES = 128 * 1024**2
MAX_FILE_BYTES = 2 * 1024**3
MAX_TOTAL_BYTES = 16 * 1024**3
"""Most bytes in the whole backup, after decompression."""

MAX_SIDE = 2_000
"""Most columns or rows of a grid, as in the import."""
MAX_COLORS = 65_536
MAX_TEXT = 100_000
MAX_COUNT = 10**9
MAX_PIXELS = 1e7
MAX_CELL_SIZE = 1e3
MAX_SECONDS = 1e9
YEARS = range(1971, 9999)
"""Years that every system can convert to local time."""

BAD_FILE_ERRORS = (
    zipfile.BadZipFile,
    zlib.error,
    OSError,
    EOFError,
    RuntimeError,
    ValueError,
    LookupError,
    TypeError,
    OverflowError,
)
"""What reading a damaged or forged file may raise."""


class ZipBackupArchive:
    """BackupArchive on .zip files."""

    def write(
        self, path: Path, projects: Iterable[ProjectBackup], stash: Stash
    ) -> None:
        """Write a backup and check it before it takes its final name.

        Args:
            path: Backup file. It is replaced only by a complete backup.
            projects: The projects to export.
            stash: The skeins to export, when there are any.

        Raises:
            InvalidBackupError: If the projects do not fit in a backup.
            OSError: If the file cannot be written.
        """
        handle, name = tempfile.mkstemp(
            dir=path.parent, prefix=".tramatrack-", suffix=".tmp"
        )
        temporary = Path(name)
        try:
            with (
                os.fdopen(handle, "wb") as file,
                zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive,
            ):
                count = 0
                has_photos = False
                for count, project in enumerate(projects, start=1):
                    _write_project(archive, count, project)
                    has_photos = has_photos or bool(project.photos)
                version = _version(stash, has_photos)
                # From version 2 on the entry is expected, even when empty.
                if version >= 2:
                    skeins = [_stock_data(key, stock) for key, stock in stash.items()]
                    archive.writestr(STASH, _to_json({"skeins": skeins}))
                manifest = {"format": FORMAT, "version": version, "projects": count}
                archive.writestr(MANIFEST, _to_json(manifest))
            with _open(temporary) as archive, _bad_file_is_invalid():
                _read_contents(archive)
            temporary.replace(path)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise

    @contextmanager
    def read(self, path: Path) -> Iterator[BackupContents]:
        """Open a backup and check all of it.

        Args:
            path: Backup file.

        Yields:
            The projects and the skeins. The files of the projects can be
            opened only inside the with block.

        Raises:
            InvalidBackupError: If the file is not a whole, valid backup.
            BackupTooNewError: If it has a newer layout.
        """
        with _open(path) as archive:
            with _bad_file_is_invalid():
                contents = _read_contents(archive)
            yield contents


@contextmanager
def _bad_file_is_invalid() -> Iterator[None]:
    try:
        yield
    except BAD_FILE_ERRORS as error:
        msg = f"not a valid backup: {error}"
        raise InvalidBackupError(msg) from error


def _open(path: Path) -> zipfile.ZipFile:
    with _bad_file_is_invalid():
        return zipfile.ZipFile(path)


def _to_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _project_entry(number: int) -> str:
    return f"projetos/{number}/projeto.json"


def _file_entry(number: int, name: str) -> str:
    return f"projetos/{number}/arquivos/{name}"


# Writing


def _photo_entry(number: int, name: str) -> str:
    return f"projetos/{number}/fotos/{name}"


def _write_project(
    archive: zipfile.ZipFile, number: int, project: ProjectBackup
) -> None:
    names: list[str] = []
    used: set[str] = set()
    for file in project.files:
        name = _free_name(file.name, used)
        used.add(name.casefold())
        names.append(name)
        _write_file(archive, _file_entry(number, name), file, zipfile.ZIP_DEFLATED)
    photos: list[list[str]] = []
    used = set()
    for photo in project.photos:
        name = _free_name(photo.file.name, used)
        used.add(name.casefold())
        photos.append([name, photo.added_at.isoformat()])
        # JPG and PNG are compressed already.
        entry = _photo_entry(number, name)
        _write_file(archive, entry, photo.file, zipfile.ZIP_STORED)
    data = _project_data(project, names)
    if photos:
        data["photos"] = photos
    archive.writestr(_project_entry(number), _to_json(data))


def _write_file(
    archive: zipfile.ZipFile, name: str, file: BackupFile, compression: int
) -> None:
    entry = zipfile.ZipInfo(name, time.localtime()[:6])
    entry.compress_type = compression
    with (
        file.open() as source,
        archive.open(entry, "w", force_zip64=True) as target,
    ):
        while block := source.read(1024 * 1024):
            target.write(block)


def _free_name(name: str, used: set[str]) -> str:
    """Return a safe name not used yet, on systems that ignore case too."""
    safe = safe_file_name(name)
    path = Path(safe)
    number = 2
    while safe.casefold() in used:
        # Shortened so that the number is never cut off.
        safe = safe_file_name(f"{path.stem[:40]} ({number}){path.suffix}")
        number += 1
    return safe


def _project_data(project: ProjectBackup, files: list[str]) -> dict[str, object]:
    accessed_at = project.last_accessed_at
    chart, view = project.chart, project.view
    setup = project.fabric_setup
    return {
        "name": project.name,
        "created_at": project.created_at.isoformat(),
        "last_accessed_at": None if accessed_at is None else accessed_at.isoformat(),
        "in_trash": project.in_trash,
        "status": project.status.value,
        "designer": {"name": project.designer.name, "source": project.designer.source},
        "folder": project.folder,
        "fabric_setup": None
        if setup is None
        else {"count": setup.count, "strands": setup.strands},
        "chart": None if chart is None else _chart_data(chart, project.done),
        "sessions": [
            {
                "started_at": session.started_at.isoformat(),
                "ended_at": session.ended_at.isoformat(),
                "seconds": session.counted.total_seconds(),
                "stitches": [
                    [color, count] for color, count in sorted(session.stitches.items())
                ],
            }
            for session in project.sessions
        ],
        "view": None
        if view is None
        else {
            "mode": view.mode,
            "fitted": view.fitted,
            "cell_size": view.cell_size,
            "center_col": view.center_col,
            "center_row": view.center_row,
            "active_color": view.active_color,
            "fabric": view.fabric,
        },
        # Older applications ignore these two, so the version stays the same.
        "spent": [[*key, taken] for key, taken in project.spent],
        "informed": [list(key) for key in project.informed],
        "files": files,
    }


def _version(stash: Stash, has_photos: bool) -> int:
    """Return the oldest layout that holds the photos and the skeins."""
    if has_photos:
        return VERSION
    if any(stock.started for stock in stash.values()):
        return 3
    return 2 if stash else 1


def _stock_data(key: ThreadKey, stock: Stock) -> list[object]:
    # The quarters of the started skein only when there is one (version 3).
    started = [stock.started] if stock.started else []
    return [*key, stock.skeins, *started]


def _chart_data(
    chart: StitchChart, done: frozenset[tuple[int, int]]
) -> dict[str, object]:
    columns: defaultdict[int, list[int]] = defaultdict(list)
    for row, col in sorted(done):
        if row < chart.grid.rows and col < chart.grid.cols:
            columns[row].append(col)
    return {
        "cols": chart.grid.cols,
        "rows": chart.grid.rows,
        "corners": chart.grid.corners,
        "colors": [
            {
                "name": color.name,
                "rgb": color.rgb,
                "symbol": color.symbol,
                "brand": color.brand,
                "code": color.code,
                "fabric": color.fabric,
                "suggested": color.suggested,
            }
            for color in chart.colors
        ],
        "cells": chart.cells,
        "halves": [[half.row, half.col, half.color] for half in chart.halves],
        # For each row, the columns of the stitches done.
        "done": [columns.get(row, []) for row in range(chart.grid.rows)],
    }


# Reading. Anything unexpected raises one of BAD_FILE_ERRORS.


def _read_contents(archive: zipfile.ZipFile) -> BackupContents:
    """Read the projects and the skeins, and check the whole file."""
    manifest = _dict(_load_json(archive, MANIFEST, MAX_MANIFEST_BYTES))
    if manifest["format"] != FORMAT:
        raise ValueError("unknown format")
    version = _int(manifest["version"], 1)
    if version > VERSION:
        msg = "the backup was made by a newer version"
        raise BackupTooNewError(msg)
    count = _int(manifest["projects"], 0, MAX_PROJECTS)

    entries = archive.infolist()
    names = {entry.filename for entry in entries}
    if len(names) != len(entries):
        raise ValueError("repeated entries")
    if sum(entry.file_size for entry in entries) > MAX_TOTAL_BYTES:
        raise ValueError("the backup is too large")
    if any(entry.file_size > MAX_FILE_BYTES for entry in entries):
        raise ValueError("a file is too large")

    expected = {MANIFEST}
    stash: Stash = {}
    if version >= 2:
        expected.add(STASH)
        stash = _stash(_dict(_load_json(archive, STASH, MAX_STASH_BYTES)))
    projects: list[ProjectBackup] = []
    for number in range(1, count + 1):
        entry = _project_entry(number)
        data = _dict(_load_json(archive, entry, MAX_PROJECT_BYTES))
        files = _file_names(data["files"])
        expected.add(entry)
        expected.update(_file_entry(number, name) for name in files)
        photos = _photo_names(data.get("photos", []))
        expected.update(_photo_entry(number, name) for name, _ in photos)
        projects.append(
            _project(
                data,
                tuple(
                    BackupFile(name, partial(archive.open, _file_entry(number, name)))
                    for name in files
                ),
                tuple(
                    BackupPhoto(
                        BackupFile(
                            name, partial(archive.open, _photo_entry(number, name))
                        ),
                        added_at,
                    )
                    for name, added_at in photos
                ),
            )
        )
    if names != expected:
        raise ValueError("unexpected or missing entries")
    if archive.testzip() is not None:
        raise ValueError("damaged entry")
    return BackupContents(projects, stash)


def _stash(data: Mapping[str, Any]) -> Stash:
    stash: dict[ThreadKey, Stock] = {}
    for item in _list(data["skeins"], MAX_STASH_COLORS):
        brand, code, skeins, *started = _list(item, 4)
        key = _key(brand, code)
        if key in stash:
            raise ValueError("a repeated thread")
        quarters = _int(started[0], 0, MAX_STARTED) if started else 0
        stash[key] = Stock(_int(skeins, 0, MAX_SKEINS), quarters)
    return stash


def _load_json(archive: zipfile.ZipFile, name: str, limit: int) -> object:
    entry = archive.getinfo(name)
    if entry.file_size > limit:
        msg = f"{name} is too large"
        raise ValueError(msg)
    value: object = json.loads(archive.read(entry).decode("utf-8"))
    return value


def _file_names(value: object) -> list[str]:
    names = [_text(name) for name in _list(value, MAX_FILES)]
    if not all(is_safe_file_name(name) for name in names):
        raise ValueError("unsafe file name")
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("repeated file name")
    return names


def _photo_names(value: object) -> list[tuple[str, datetime]]:
    photos = [_list(item, 2) for item in _list(value, MAX_PHOTOS)]
    names = [_text(name) for name, _ in photos]
    if not all(is_safe_file_name(name) and is_photo_name(name) for name in names):
        raise ValueError("unsafe photo name")
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError("repeated photo name")
    return [
        (name, _moment(added_at))
        for name, (_, added_at) in zip(names, photos, strict=True)
    ]


def _project(
    data: Mapping[str, Any],
    files: tuple[BackupFile, ...],
    photos: tuple[BackupPhoto, ...],
) -> ProjectBackup:
    designer = _dict(data["designer"])
    chart = None if data["chart"] is None else _chart(_dict(data["chart"]))
    colors = 0 if chart is None else len(chart.colors)
    return ProjectBackup(
        name=clean_name(_text(data["name"])),
        created_at=_moment(data["created_at"]),
        last_accessed_at=(
            None
            if data["last_accessed_at"] is None
            else _moment(data["last_accessed_at"])
        ),
        in_trash=_bool(data["in_trash"]),
        status=ProjectStatus(_text(data["status"])),
        designer=DesignerCredit(_text(designer["name"]), _text(designer["source"])),
        folder=None if data["folder"] is None else _text(data["folder"]),
        chart=chart,
        done=(
            frozenset() if chart is None else _done(_dict(data["chart"]), chart.grid)
        ),
        sessions=tuple(_session(_dict(item)) for item in _list(data["sessions"])),
        view=None if data["view"] is None else _view(_dict(data["view"]), colors),
        files=files,
        photos=photos,
        # Backups made before RF55 do not have it.
        fabric_setup=_fabric_setup(data.get("fabric_setup")),
        # Backups made before RF56 have neither.
        spent=tuple(_spent(item) for item in _list(data.get("spent", []))),
        informed=_informed(data.get("informed", [])),
    )


def _spent(value: object) -> tuple[ThreadKey, bool]:
    brand, code, taken = _list(value, 3)
    return _key(brand, code), _bool(taken)


def _informed(value: object) -> tuple[ThreadKey, ...]:
    keys = []
    for item in _list(value, MAX_STASH_COLORS):
        brand, code = _list(item, 2)
        keys.append(_key(brand, code))
    if len(set(keys)) != len(keys):
        raise ValueError("a repeated thread")
    return tuple(keys)


def _key(brand: object, code: object) -> ThreadKey:
    key = thread_key(_text(brand), _text(code))
    if not key[0]:
        raise ValueError("an empty thread")
    return key


def _fabric_setup(value: object) -> FabricSetup | None:
    if value is None:
        return None
    data = _dict(value)
    return FabricSetup(
        _int(data["count"], 0), _int(data["strands"], MIN_STRANDS, MAX_STRANDS)
    )


def _chart(data: Mapping[str, Any]) -> StitchChart:
    cols, rows = _int(data["cols"], 1, MAX_SIDE), _int(data["rows"], 1, MAX_SIDE)
    top_left, top_right, bottom_right, bottom_left = (
        _point(corner) for corner in _list(data["corners"], 4)
    )
    colors = [_dict(color) for color in _list(data["colors"], MAX_COLORS)]
    return StitchChart(
        grid=Grid(cols, rows, top_left, top_right, bottom_right, bottom_left),
        colors=tuple(_color(color) for color in colors),
        cells=tuple(
            tuple(_int(index, 0, MAX_COLORS) for index in _list(row, MAX_SIDE))
            for row in _list(data["cells"], MAX_SIDE)
        ),
        halves=tuple(_half(half) for half in _list(data["halves"])),
    )


def _color(data: Mapping[str, Any]) -> ChartColor:
    red, green, blue = (_int(value, 0, 255) for value in _list(data["rgb"], 3))
    return ChartColor(
        name=_text(data["name"]),
        rgb=(red, green, blue),
        symbol=_text(data["symbol"]),
        brand=_text(data["brand"]),
        code=_text(data["code"]),
        fabric=_bool(data["fabric"]),
        # Backups made before RF20 do not have it.
        suggested=_bool(data.get("suggested", False)),
    )


def _half(value: object) -> HalfStitch:
    row, col, color = (_int(number, 0, MAX_COLORS) for number in _list(value, 3))
    return HalfStitch(row, col, color)


def _point(value: object) -> Point:
    x, y = (_float(number, -MAX_PIXELS, MAX_PIXELS) for number in _list(value, 2))
    return x, y


def _done(data: Mapping[str, Any], grid: Grid) -> frozenset[tuple[int, int]]:
    rows = _list(data["done"], grid.rows)
    return frozenset(
        (row, _int(col, 0, grid.cols - 1))
        for row, cols in enumerate(rows)
        for col in _list(cols, grid.cols)
    )


def _session(data: Mapping[str, Any]) -> EmbroiderySession:
    started_at, ended_at = _moment(data["started_at"]), _moment(data["ended_at"])
    if ended_at < started_at:
        raise ValueError("a session ends before it starts")
    stitches: dict[int, int] = {}
    for item in _list(data["stitches"], MAX_COLORS):
        color, count = _list(item, 2)
        stitches[_int(color, 0, MAX_COLORS)] = _int(count, -MAX_COUNT, MAX_COUNT)
    return EmbroiderySession(
        started_at,
        ended_at,
        timedelta(seconds=_float(data["seconds"], 0, MAX_SECONDS)),
        stitches=stitches,
    )


def _view(data: Mapping[str, Any], colors: int) -> ViewState:
    active = data["active_color"]
    return ViewState(
        mode=_text(data["mode"]),
        fitted=_bool(data["fitted"]),
        cell_size=_float(data["cell_size"], -MAX_CELL_SIZE, MAX_CELL_SIZE),
        center_col=_float(data["center_col"], -MAX_PIXELS, MAX_PIXELS),
        center_row=_float(data["center_row"], -MAX_PIXELS, MAX_PIXELS),
        active_color=None if active is None else _int(active, 0, colors - 1),
        # Backups made before there was a choice of fabric have none.
        fabric=_text(data.get("fabric", DEFAULT_FABRIC)),
    )


def _dict(value: object) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise TypeError("expected an object")
    return value


def _list(value: object, most: int = MAX_COUNT) -> list[Any]:
    if not isinstance(value, list) or len(value) > most:
        raise TypeError("expected a list within the limit")
    return value


def _text(value: object) -> str:
    if not isinstance(value, str) or len(value) > MAX_TEXT or "\0" in value:
        raise TypeError("expected a text within the limit")
    value.encode("utf-8")  # A lone surrogate cannot be saved.
    return value


def _bool(value: object) -> bool:
    if not isinstance(value, bool):
        raise TypeError("expected true or false")
    return value


def _int(value: object, least: int, most: int = MAX_COUNT) -> int:
    if type(value) is not int or not least <= value <= most:
        raise ValueError("expected a whole number within the limits")
    return value


def _float(value: object, least: float, most: float) -> float:
    # The comparison is false for NaN too.
    if type(value) not in (int, float) or not least <= value <= most:  # type: ignore[operator]
        raise ValueError("expected a number within the limits")
    return float(value)  # type: ignore[arg-type]


def _moment(value: object) -> datetime:
    moment = datetime.fromisoformat(_text(value))
    if moment.tzinfo is None:
        raise ValueError("a date without time zone")
    moment = moment.astimezone(UTC)
    if moment.year not in YEARS:
        raise ValueError("a date out of range")
    return moment
