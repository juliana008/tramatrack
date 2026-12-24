"""Fabric count and strands a project is stitched with (RF55)."""

from dataclasses import dataclass

FABRIC_COUNTS = (11, 14, 16, 18)
"""Aida fabrics offered, in stitches per inch."""

COMMON_STRANDS = (1, 2, 3)
"""Numbers of strands offered directly."""

MIN_STRANDS = 1
MAX_STRANDS = 12


class InvalidFabricSetupError(ValueError):
    """The fabric count or the number of strands is not accepted."""


@dataclass(frozen=True)
class FabricSetup:
    """The fabric and the thread of a project.

    Attributes:
        count: Stitches per inch of the Aida fabric.
        strands: Strands of thread in each stitch.
    """

    count: int = 14
    strands: int = 2

    def __post_init__(self) -> None:
        """Refuse values the app does not offer.

        Raises:
            InvalidFabricSetupError: If the count or the strands are not
                accepted.
        """
        if self.count not in FABRIC_COUNTS:
            msg = f"unknown fabric count: {self.count}"
            raise InvalidFabricSetupError(msg)
        if not MIN_STRANDS <= self.strands <= MAX_STRANDS:
            msg = f"strands must be from {MIN_STRANDS} to {MAX_STRANDS}"
            raise InvalidFabricSetupError(msg)


DEFAULT_FABRIC_SETUP = FabricSetup()
"""Aida 14 with 2 strands, until the person chooses another default."""
