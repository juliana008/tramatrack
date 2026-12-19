"""Reject PDF and image files outside the folders that may hold them.

Charts imported by users must never reach the repository. This check runs as
a pre-commit hook and in CI, on top of the .gitignore rules. A file is refused
when its extension or its first bytes say it is a PDF or an image, unless it
lives in one of the allowed folders.
"""

import sys
from collections.abc import Sequence
from pathlib import Path, PurePosixPath

BLOCKED_EXTENSIONS = frozenset(
    {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
)

ALLOWED_FOLDERS = (
    PurePosixPath("tests/fixtures/synthetic"),
    PurePosixPath("assets/icon"),
    PurePosixPath("docs/img"),
)

SIGNATURES = (
    b"%PDF-",
    b"\x89PNG\r\n\x1a\n",
    b"\xff\xd8\xff",
    b"II*\x00",
    b"MM\x00*",
)

HEADER_SIZE = 12


def has_blocked_signature(header: bytes) -> bool:
    """Tell whether the first bytes of a file belong to a PDF or an image.

    Args:
        header: The first bytes of the file.

    Returns:
        True when the bytes start like a PDF, PNG, JPEG, TIFF, WEBP or BMP.
    """
    if header.startswith(SIGNATURES):
        return True
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return True
    # "BM" alone is too weak: also require the four reserved header bytes,
    # which are zero in a bitmap and never zero in a text file.
    return header[:2] == b"BM" and header[6:10] == b"\x00\x00\x00\x00"


def is_allowed_location(path: PurePosixPath) -> bool:
    """Tell whether a repository path is inside one of the allowed folders.

    Args:
        path: The path relative to the repository root.

    Returns:
        True when the path is inside an allowed folder.
    """
    if ".." in path.parts:
        return False
    return any(path.is_relative_to(folder) for folder in ALLOWED_FOLDERS)


def read_header(path: Path) -> bytes:
    """Read the first bytes of a file.

    Args:
        path: The file to read.

    Returns:
        The first bytes, or nothing when the file cannot be read.
    """
    try:
        with path.open("rb") as file:
            return file.read(HEADER_SIZE)
    except OSError:
        return b""


def is_blocked(name: str) -> bool:
    """Tell whether a file must be kept out of the repository.

    Args:
        name: The file path relative to the repository root, with either
            forward slashes or backslashes.

    Returns:
        True when the file is a PDF or an image outside the allowed folders.
    """
    path = PurePosixPath(name.replace("\\", "/"))
    if is_allowed_location(path):
        return False
    if path.suffix.lower() in BLOCKED_EXTENSIONS:
        return True
    return has_blocked_signature(read_header(Path(name)))


def main(argv: Sequence[str] | None = None) -> int:
    """Check the files passed on the command line.

    Args:
        argv: The file paths to check. Defaults to the command line arguments.

    Returns:
        0 when no file is blocked, 1 otherwise.
    """
    names = sys.argv[1:] if argv is None else argv
    blocked = [name for name in names if is_blocked(name)]
    if not blocked:
        return 0
    folders = ", ".join(f"{folder}/" for folder in ALLOWED_FOLDERS)
    print(f"Refused: PDF and image files are only allowed in {folders}")
    for name in blocked:
        print(f"  {name}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
