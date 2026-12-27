"""Use cases for the preferences of the person."""

import json
from collections.abc import Iterable
from enum import StrEnum

from tramatrack.application.ports import SettingsRepository
from tramatrack.domain.equivalents import default_equivalent_brand
from tramatrack.domain.fabric_setup import DEFAULT_FABRIC_SETUP, FabricSetup
from tramatrack.domain.threads import ANCHOR, DMC

TEXT_SIZE = "text_size"
WELCOME_SEEN = "welcome_seen"
FABRIC_COUNT = "fabric_count"
STRANDS = "strands"
SHOW_EQUIVALENT = "show_equivalent"
"""Read only: what versions before the choice of the brand saved."""
MAIN_BRAND = "main_brand"
EQUIVALENT_BRAND = "equivalent_brand"
NO_EQUIVALENT = "-"
"""Saved when the person wants no equivalents."""
LEFT_OUT_DISMISSED = "left_out_dismissed"
SWATCH_SYMBOLS = "swatch_symbols"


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

    def default_fabric_setup(self) -> FabricSetup:
        """Return the fabric and strands of new projects.

        Aida 14 with 2 strands when none was saved or the value is unknown.
        """
        try:
            return FabricSetup(
                int(self._settings.get(FABRIC_COUNT) or DEFAULT_FABRIC_SETUP.count),
                int(self._settings.get(STRANDS) or DEFAULT_FABRIC_SETUP.strands),
            )
        except ValueError:
            return DEFAULT_FABRIC_SETUP

    def set_default_fabric_setup(self, setup: FabricSetup) -> None:
        """Save the fabric and strands of new projects.

        Args:
            setup: Setup chosen by the person.
        """
        self._settings.set(FABRIC_COUNT, str(setup.count))
        self._settings.set(STRANDS, str(setup.strands))

    def main_brand(self) -> str:
        """Return the brand of the suggestions of new charts, Anchor at first."""
        return self._settings.get(MAIN_BRAND) or ANCHOR

    def set_main_brand(self, brand: str) -> None:
        """Save the main brand.

        Args:
            brand: Brand chosen by the person.
        """
        self._settings.set(MAIN_BRAND, brand)

    def equivalent_brand(self, main: str) -> str:
        """Return the brand of the equivalents, or an empty text for none.

        Args:
            main: The main brand, which is never its own equivalent.
        """
        saved = self._settings.get(EQUIVALENT_BRAND)
        if saved is None and self._settings.get(SHOW_EQUIVALENT) == "no":
            saved = NO_EQUIVALENT
        if saved == NO_EQUIVALENT:
            return ""
        if saved in (ANCHOR, DMC) and saved != main:
            return saved
        return default_equivalent_brand(main)

    def set_equivalent_brand(self, brand: str) -> None:
        """Save the brand of the equivalents.

        Args:
            brand: Anchor, DMC, or an empty text for none.
        """
        self._settings.set(EQUIVALENT_BRAND, brand or NO_EQUIVALENT)

    def swatch_symbols(self) -> bool | None:
        """Whether the color samples of "Conferir pontos" show symbols.

        None while the person was never asked; they are not shown then.
        """
        saved = self._settings.get(SWATCH_SYMBOLS)
        return None if saved is None else saved == "yes"

    def set_swatch_symbols(self, show: bool) -> None:
        """Save whether to show the symbols on the color samples.

        Args:
            show: The choice of the person.
        """
        self._settings.set(SWATCH_SYMBOLS, "yes" if show else "no")

    def dismissed_left_out(self) -> set[tuple[int, str]]:
        """Return the colors whose "not counted" warning was closed.

        Each one is the project id and the name of the color. Nothing when the
        saved value cannot be read.
        """
        try:
            saved = json.loads(self._settings.get(LEFT_OUT_DISMISSED) or "[]")
            return {(int(project), str(color)) for project, color in saved}
        except (TypeError, ValueError):
            return set()

    def dismiss_left_out(self, colors: Iterable[tuple[int, str]]) -> None:
        """Remember not to warn again about these colors.

        Args:
            colors: Project id and name of each color of the closed warning.
        """
        dismissed = self.dismissed_left_out() | set(colors)
        self._settings.set(LEFT_OUT_DISMISSED, json.dumps(sorted(dismissed)))

    def welcome_seen(self) -> bool:
        """Whether the first explanation was already shown."""
        return self._settings.get(WELCOME_SEEN) is not None

    def mark_welcome_seen(self) -> None:
        """Remember not to show the first explanation again."""
        self._settings.set(WELCOME_SEEN, "yes")
