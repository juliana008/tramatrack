"""Where the person left the chart: view mode, zoom, position and active color."""

from dataclasses import dataclass

DEFAULT_FABRIC = "raw"
"""Name of the fabric color of a project the person did not change."""


@dataclass(frozen=True)
class ViewState:
    """How the embroider screen shows a chart, to restore it later (RF26).

    The position is the chart point at the middle of the view, in cells, so it
    does not depend on the window size.

    Attributes:
        mode: Name of the view mode.
        fitted: Whether the whole chart was in sight, following the window.
        cell_size: Zoom, in screen pixels per cell; used when not fitted.
        center_col: Column at the middle of the view, in cells from the left.
        center_row: Row at the middle of the view, in cells from the top.
        active_color: Index of the active color, or None for all colors.
        fabric: Name of the color the fabric is drawn with.
    """

    mode: str
    fitted: bool = True
    cell_size: float = 1.0
    center_col: float = 0.0
    center_row: float = 0.0
    active_color: int | None = None
    fabric: str = DEFAULT_FABRIC
