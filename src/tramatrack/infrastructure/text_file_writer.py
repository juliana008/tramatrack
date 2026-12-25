"""Writes plain text files the person asks for."""

from pathlib import Path


class Utf8TextFileWriter:
    """TextFileWriter that writes UTF-8, with the line ends of the system."""

    def write(self, path: Path, text: str) -> None:
        """Write the text, replacing the file if it exists.

        Args:
            path: Where to write.
            text: What to write.

        Raises:
            OSError: If the file cannot be written.
        """
        path.write_text(text, encoding="utf-8")
