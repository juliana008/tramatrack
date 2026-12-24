"""Use cases for the preferences of the person."""

from enum import StrEnum

from tramatrack.application.ports import SettingsRepository

TEXT_SIZE = "text_size"
WELCOME_SEEN = "welcome_seen"


class TextSize(StrEnum):
    """Size of the text of the app."""

    NORMAL = "normal"
    LARGE = "large"
    LARGER = "larger"


class ManageSettings:
    """Read and change the preferences."""

    def __init__(self, settings: SettingsRepository) -> None:
        """Build the use cases.

        Args:
            settings: Where preferences are saved.
        """
        self._settings = settings

    def text_size(self) -> TextSize:
        """Return the chosen text size, normal when none or unknown."""
        try:
            return TextSize(self._settings.get(TEXT_SIZE) or TextSize.NORMAL)
        except ValueError:
            return TextSize.NORMAL

    def set_text_size(self, size: TextSize) -> None:
        """Save the text size.

        Args:
            size: Size chosen by the person.
        """
        self._settings.set(TEXT_SIZE, size.value)

    def welcome_seen(self) -> bool:
        """Whether the first explanation was already shown."""
        return self._settings.get(WELCOME_SEEN) is not None

    def mark_welcome_seen(self) -> None:
        """Remember not to show the first explanation again."""
        self._settings.set(WELCOME_SEEN, "yes")
