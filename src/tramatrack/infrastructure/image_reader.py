"""ChartReader for PNG and JPG files."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from tramatrack.application.chart_import import (
    ChartImage,
    ChartKind,
    UnreadableFileError,
)

EXTENSIONS = frozenset({".png", ".jpg", ".jpeg"})


class ImageChartReader:
    """Read PNG and JPG charts with Pillow."""

    def can_read(self, path: Path) -> bool:
        """Say whether the extension is .png, .jpg or .jpeg."""
        return path.suffix.lower() in EXTENSIONS

    def read(self, path: Path) -> ChartImage:
        """Read an image chart.

        Transparent pixels become white, and the camera orientation of
        phone photos is applied.

        Args:
            path: The file.

        Returns:
            The chart as RGB pixels.

        Raises:
            UnreadableFileError: If the file is not a valid image.
        """
        try:
            with Image.open(path) as opened:
                picture = ImageOps.exif_transpose(opened)
                rgba = picture.convert("RGBA")
                dpi = _dpi(opened.info.get("dpi"))
        except (
            OSError,
            UnidentifiedImageError,
            Image.DecompressionBombError,
            ValueError,
        ) as error:
            msg = f"Cannot read image {path.name}"
            raise UnreadableFileError(msg) from error
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        flat = Image.alpha_composite(background, rgba).convert("RGB")
        return ChartImage(np.asarray(flat, dtype=np.uint8), ChartKind.IMAGE, 1, dpi)


def _dpi(info: object) -> float | None:
    if isinstance(info, tuple) and info and float(info[0]) > 1:
        return float(info[0])
    return None
