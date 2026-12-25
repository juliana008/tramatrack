"""Use case to save the shopping list where the person chooses (RF45)."""

from pathlib import Path

from tramatrack.application.ports import TextFileWriter


class SaveShoppingList:
    """Save the text of a shopping list to a file."""

    def __init__(self, writer: TextFileWriter) -> None:
        """Build the use case.

        Args:
            writer: Writes the file.
        """
        self._writer = writer

    def run(self, path: Path, text: str) -> None:
        """Save the list.

        Args:
            path: File the person chose.
            text: The list, ready to be read.

        Raises:
            OSError: If the file cannot be written.
        """
        self._writer.write(path, text)
