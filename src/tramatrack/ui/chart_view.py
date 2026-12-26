"""The chart of a project, to zoom, pan and read on the embroider screen.

Only the cells in sight that need repainting are painted: the colors come from
an image with one pixel per cell, scaled up without smoothing, and the symbols
and the cross of the done stitches from small pictures drawn once per zoom.
This keeps a 300 x 300 chart smooth (RNF07).

The row and column numbers sit next to the chart and stay on the edges of
the view when the chart is scrolled past them (RF24).
"""

import math
from enum import Enum

import numpy as np
from PySide6.QtCore import QEvent, QLineF, QPoint, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QFont,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QNativeGestureEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPixmap,
    QPolygonF,
    QResizeEvent,
    QWheelEvent,
)
from PySide6.QtWidgets import QAbstractScrollArea, QFrame, QWidget

from tramatrack.domain.colors import Rgb
from tramatrack.domain.progress import StitchProgress
from tramatrack.domain.stitch_chart import ChartColor, StitchChart
from tramatrack.domain.view_state import DEFAULT_FABRIC
from tramatrack.ui.style import BACKGROUND, MUTED
from tramatrack.ui.widgets import scaled_px

FABRIC = "#E9E2D4"
"""Fabric as approved in the prototype."""
FABRICS = {
    DEFAULT_FABRIC: ("Cru", FABRIC),
    "gray": ("Cinza", "#9A958C"),
    "blue": ("Azul acinzentado", "#7F8FA6"),
    "green": ("Verde escuro", "#5E7A66"),
}
"""Fabric colors to choose from: what each one is called and its color. The
darker ones make light threads stand out."""
"""Color of the cells left as fabric."""
DARK_INK = "#2E2A26"
"""Symbol color on light cells."""
LIGHT_INK = "#FFFFFF"
"""Symbol color on dark cells."""
SYMBOL_ONLY_CELL = "#FFFFFF"
"""Cell color in the symbols-only mode."""
DONE_SYMBOLS_CELL = (0xA9, 0xC4, 0xB1)
"""Cell color of a done stitch in the symbols-only mode: a clear sage green."""
DONE_BASE = (0xFB, 0xF8, 0xF3)
"""Color a done stitch is mixed with (#FBF8F3)."""
DONE_MIX = 0.65
"""Share of the thread color kept in a done stitch."""
DIM_OPACITY = 0.2
"""Opacity of the stitches of the colors that are not the active one."""
DONE_LINE = QColor(46, 42, 38)
"""Ink of the cross over a done stitch."""
DONE_HALO = QColor(255, 255, 255, 200)
"""Edge around the cross, so it also reads on dark threads."""
DONE_INSET = 0.18
"""Room around the cross, as a share of the cell."""
DONE_WIDTH = 0.12
"""Thickness of the cross, as a share of the cell."""
HALO_MIN_CELL = 10.0
"""Smaller cells have no room for the edge of the cross."""
"""Thin diagonal line over a done stitch: rgba(46, 42, 38, 0.55)."""
AREA_BLUE = QColor("#2F6FB0")
"""Border of the area being selected."""
AREA_FILL = QColor(47, 111, 176, 36)
"""Fill of the area being selected: rgba(47, 111, 176, 0.14)."""
AREA_LABEL_HEIGHT = 22
FOCUS_MIN_PX = 12
"""Smallest side of the ring of the next stitch to do."""
"""Height of the label above the area."""
GRID_LINE = QColor(0, 0, 0, 140)
"""Thin grid line: black at 55% opacity."""

HEAVY_LINE = QColor(0, 0, 0)
"""Every tenth grid line and the outer border: solid black."""
ARROW = "#8C8172"
"""Color of the center arrows."""
ARROW_SIZE = 6
"""Height of a center arrow, in screen pixels."""
HEAVY_MIN_STEP = 8.0
"""Tenth lines are drawn while ten cells span at least this many pixels."""

MARGIN = 40
"""Space around the chart, in screen pixels, for the edge numbers."""
NUMBER_GAP = 9
"""Space between the chart and its edge numbers."""
NUMBER_HEIGHT = 16
"""Height of a column number."""
NUMBER_WIDTH = 28
"""Width of a row number."""
NUMBER_EVERY = 10
"""The edges show 1 and every tenth row and column."""

PAN_BUTTONS = (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton)
"""Mouse buttons that drag the chart."""
ZOOM_STEP = 1.25
"""Zoom change of one wheel notch or one key press."""
MAX_CELL = 80.0
"""Largest zoom, in screen pixels per cell."""
MIN_FIT_SHARE = 0.5
"""Smallest zoom, as a share of the zoom that fits the whole chart."""
GRID_MIN_CELL = 4.0
"""Grid lines are drawn from this cell size on."""
SYMBOL_MIN_CELL = 6.0
"""Symbols are drawn from this cell size on."""
WHEEL_NOTCH = 120
"""Wheel angle of one notch, in eighths of a degree."""
REDRAW_ALL_ABOVE = 2000
"""Changing more stitches than this redraws the whole cell image."""
NOTCH_PIXELS = 60
"""How far one wheel notch scrolls, in screen pixels."""
KEY_PIXELS = 40
"""Step of the scroll bars, in screen pixels."""
ARROW_STEPS = {
    Qt.Key.Key_Up: (-1, 0),
    Qt.Key.Key_Down: (1, 0),
    Qt.Key.Key_Left: (0, -1),
    Qt.Key.Key_Right: (0, 1),
}
"""Rows and columns each arrow key moves the highlighted cell."""
CURSOR_INK = "#2E2A26"
"""Dark line of the highlighted cell, between two white ones."""


class ViewMode(Enum):
    """How the cells are drawn (RF21)."""

    ORIGINAL = "original"
    """Color only."""
    SYMBOLS = "symbols"
    """White cell with the symbol."""
    COLOR_SYMBOLS = "color_symbols"
    """Color with the symbol in a contrasting ink."""


def ink_for(rgb: Rgb) -> str:
    """Return the symbol color that reads best on a cell color.

    Args:
        rgb: Color of the cell.

    Returns:
        DARK_INK or LIGHT_INK, whichever contrasts more with the cell.
    """
    lum = _luminance(rgb)
    on_dark = (_luminance((255, 255, 255)) + 0.05) / (lum + 0.05)
    on_light = (lum + 0.05) / (_luminance((46, 42, 38)) + 0.05)
    return LIGHT_INK if on_dark > on_light else DARK_INK


def _luminance(rgb: Rgb) -> float:
    """Relative luminance of a color, as in WCAG 2."""
    parts = []
    for value in rgb:
        channel = value / 255
        parts.append(
            channel / 12.92
            if channel <= 0.03928
            else ((channel + 0.055) / 1.055) ** 2.4
        )
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def hover_text(chart: StitchChart | None, cell: tuple[int, int] | None) -> str:
    """Describe the cell under the pointer for the footer.

    Args:
        chart: The chart shown, or None.
        cell: Row and column of the cell, counted from 0, or None when the
            pointer is not over the chart.

    Returns:
        A text such as "Linha 3 · Coluna 12 · ★ Branco", or a hint when
        there is no cell.
    """
    if chart is None or cell is None:
        return "Passe o mouse sobre o gráfico"
    row, col = cell
    color = chart.colors[chart.cells[row][col]]
    where = f"Linha {row + 1} · Coluna {col + 1}"
    if color.fabric:
        return f"{where} · tecido (bloqueado)"
    return f"{where} · {color.symbol} {color.name}"


def area_label(count: int, unmark: bool, color_name: str | None) -> str:
    """Describe what an area selection will do, for the label above it.

    Args:
        count: Number of stitches that will change.
        unmark: True when the area unmarks, False when it marks.
        color_name: Name of the active color, or None for all colors.

    Returns:
        A text such as "Marcar 12 pontos (todas as cores)".
    """
    verb = "Desmarcar" if unmark else "Marcar"
    noun = "ponto" if count == 1 else "pontos"
    which = "todas as cores" if color_name is None else color_name.lower()
    return f"{verb} {count} {noun} ({which})"


def edge_numbers(count: int) -> list[int]:
    """Return the numbers shown on one edge: 1, 10, 20 and so on.

    Args:
        count: Number of rows or columns.

    Returns:
        The numbers, counted from 1.
    """
    return [1, *range(NUMBER_EVERY, count + 1, NUMBER_EVERY)][: max(count, 0)]


def is_heavy_line(index: int, count: int) -> bool:
    """Tell whether a grid line is drawn thick.

    Args:
        index: Position of the line, from 0 (the outer edge) to count.
        count: Number of rows or columns.

    Returns:
        True for the outer border and every tenth line.
    """
    return index in (0, count) or index % NUMBER_EVERY == 0


def done_color(rgb: Rgb) -> Rgb:
    """Return the color of a done stitch: the thread color mixed 65% with #FBF8F3.

    Args:
        rgb: Thread color.

    Returns:
        The washed-out color.
    """
    return (
        round(rgb[0] * DONE_MIX + DONE_BASE[0] * (1 - DONE_MIX)),
        round(rgb[1] * DONE_MIX + DONE_BASE[1] * (1 - DONE_MIX)),
        round(rgb[2] * DONE_MIX + DONE_BASE[2] * (1 - DONE_MIX)),
    )


def dim_color(rgb: Rgb) -> Rgb:
    """Return a color at 20% opacity over the chart background.

    Args:
        rgb: The color to fade.

    Returns:
        The faded color.
    """
    back = QColor(BACKGROUND)
    base = (back.red(), back.green(), back.blue())
    return (
        round(rgb[0] * DIM_OPACITY + base[0] * (1 - DIM_OPACITY)),
        round(rgb[1] * DIM_OPACITY + base[1] * (1 - DIM_OPACITY)),
        round(rgb[2] * DIM_OPACITY + base[2] * (1 - DIM_OPACITY)),
    )


def cell_rgb(
    color: ChartColor,
    mode: ViewMode,
    done: bool = False,
    dimmed: bool = False,
    fabric: str = DEFAULT_FABRIC,
) -> Rgb:
    """Return the fill color of a cell in a view mode.

    Args:
        color: Color of the cell.
        mode: View mode; in the symbols-only mode every cell is white.
        done: Whether the stitch is done.
        dimmed: Whether the stitch is faded because another color is active.
            Fabric is never faded.
        fabric: Name of the fabric color chosen, one of FABRICS.

    Returns:
        The RGB of the cell.
    """
    if color.fabric:
        ground = QColor(FABRICS.get(fabric, FABRICS[DEFAULT_FABRIC])[1])
        # The symbols-only mode is white until a fabric color is chosen.
        if mode is ViewMode.SYMBOLS and fabric not in FABRICS.keys() - {DEFAULT_FABRIC}:
            ground = QColor(SYMBOL_ONLY_CELL)
        return ground.red(), ground.green(), ground.blue()
    if mode is ViewMode.SYMBOLS:
        rgb = DONE_SYMBOLS_CELL if done else (255, 255, 255)
    else:
        rgb = done_color(color.rgb) if done else color.rgb
    return dim_color(rgb) if dimmed else rgb


def chart_image(
    chart: StitchChart,
    mode: ViewMode = ViewMode.COLOR_SYMBOLS,
    progress: StitchProgress | None = None,
    active: int | None = None,
    fabric: str = DEFAULT_FABRIC,
) -> QImage:
    """Draw the chart with one pixel per cell, fabric in its own color.

    Args:
        chart: The chart.
        mode: View mode; in the symbols-only mode every cell is white.
        progress: The stitches done, drawn washed out; None for none.
        active: Index of the active color; the stitches of the others are
            faded to 20% opacity. None fades nothing.
        fabric: Name of the fabric color chosen, one of FABRICS.

    Returns:
        An image as wide as the columns and as tall as the rows.
    """
    dimmed = [active is not None and i != active for i in range(len(chart.colors))]
    palette = np.array(
        [
            cell_rgb(c, mode, dimmed=d, fabric=fabric)
            for c, d in zip(chart.colors, dimmed, strict=True)
        ],
        dtype=np.uint8,
    ).reshape(-1, 3)
    cells = np.array(chart.cells, dtype=np.intp).reshape(chart.grid.rows, -1)
    pixels = np.ascontiguousarray(palette[cells])
    if progress is not None and progress.done_count:
        washed = [
            cell_rgb(c, mode, done=True, dimmed=d, fabric=fabric)
            for c, d in zip(chart.colors, dimmed, strict=True)
        ]
        for row, col in progress.done_cells():
            pixels[row, col] = washed[chart.cells[row][col]]
    height, width = pixels.shape[:2]
    image = QImage(pixels.data, width, height, 3 * width, QImage.Format.Format_RGB888)
    return image.copy()


class ChartView(QAbstractScrollArea):
    """The saved chart in one of three view modes, with zoom, pan and edge numbers.

    The wheel (or a pinch) zooms around the pointer, Shift and the wheel
    scroll sideways, and a trackpad that reports pixels scrolls both ways. The
    right or the middle button drags the chart. With the
    keyboard, the arrow keys move a highlighted cell, which the view follows,
    Space marks or unmarks it (RNF10), and "+" and "-" zoom. The view starts
    with the whole chart in sight and keeps it so on resize until the person zooms.
    """

    hovered = Signal(object)
    """Emitted with the (row, col) under the pointer, or None when it leaves."""
    marked = Signal()
    """Emitted after a click, a drag, an area, an undo or a redo changed stitches."""
    view_changed = Signal()
    """Emitted when the zoom, position, view mode or active color changed."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Start empty, fitted, with the pointer followed.

        Args:
            parent: Parent widget.
        """
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Gráfico")
        self.viewport().setMouseTracking(True)
        self.horizontalScrollBar().setSingleStep(KEY_PIXELS)
        self.verticalScrollBar().setSingleStep(KEY_PIXELS)
        self._chart: StitchChart | None = None
        self._image = QImage()
        self._inks: list[QColor] = []
        self._mode = ViewMode.COLOR_SYMBOLS
        self._glyphs: dict[int, QPixmap] = {}
        self._glyph_size = 0
        self._cross: QPixmap | None = None
        self._cross_cell = 0.0
        self._cell = 1.0
        self._fitted = True
        self._pending_center: tuple[float, float] | None = None
        self._hovered: tuple[int, int] | None = None
        self._drag_from: QPoint | None = None
        self._progress: StitchProgress | None = None
        self._marking: bool | None = None
        self._mark_from: QPointF | None = None
        self._active: int | None = None
        self._area: tuple[tuple[int, int], tuple[int, int]] | None = None
        self._area_unmark = False
        self._focused: tuple[int, int] | None = None
        self._cursor: tuple[int, int] | None = None
        self._cursor_shown = False

    @property
    def cursor_cell(self) -> tuple[int, int] | None:
        """The cell highlighted for the keyboard, or None when none shows."""
        return self._cursor if self._cursor_shown else None

    @property
    def focused_cell(self) -> tuple[int, int] | None:
        """The stitch with the ring of "Próximo ponto que falta", if any."""
        return self._focused

    @property
    def selecting_area(self) -> bool:
        """Whether an area is being dragged out with Shift."""
        return self._area is not None

    @property
    def active_color(self) -> int | None:
        """Index of the active color; the others are faded. None shows all."""
        return self._active

    @property
    def chart(self) -> StitchChart | None:
        """The chart shown, or None."""
        return self._chart

    @property
    def progress(self) -> StitchProgress | None:
        """The stitches marked as done, or None without a chart."""
        return self._progress

    @property
    def view_mode(self) -> ViewMode:
        """How the cells are drawn."""
        return self._mode

    @property
    def cell_size(self) -> float:
        """Current zoom, in screen pixels per cell."""
        return self._cell

    @property
    def fitted(self) -> bool:
        """Whether the whole chart is in sight and follows resizes."""
        return self._fitted

    @property
    def center_cell(self) -> tuple[float, float]:
        """Chart point at the middle of the view, as (col, row) in cells."""
        if self._chart is None:
            return 0.0, 0.0
        origin = self._origin()
        middle = self.viewport().rect().center()
        return (
            (middle.x() - origin.x()) / self._cell,
            (middle.y() - origin.y()) / self._cell,
        )

    def restore_view(
        self, fitted: bool, cell_size: float, center_col: float, center_row: float
    ) -> None:
        """Bring back a zoom and position, such as the ones saved earlier.

        The position is kept through the first resizes, because the view may
        not have its final size yet when a project is opened.

        Args:
            fitted: Whether to show the whole chart; the other arguments are
                ignored then.
            cell_size: Zoom, in screen pixels per cell.
            center_col: Column to put at the middle of the view.
            center_row: Row to put at the middle of the view.
        """
        if self._chart is None:
            return
        if fitted:
            self.fit()
            return
        self._fitted = False
        self._cell = min(max(cell_size, self._min_cell()), MAX_CELL)
        self._pending_center = (center_col, center_row)
        self._update_bars()
        self._center_on_pending()
        self.viewport().update()

    def _center_on_pending(self) -> None:
        if self._pending_center is None:
            return
        col, row = self._pending_center
        view = self.viewport().size()
        self.horizontalScrollBar().setValue(
            round(MARGIN + col * self._cell - view.width() / 2)
        )
        self.verticalScrollBar().setValue(
            round(MARGIN + row * self._cell - view.height() / 2)
        )

    def set_chart(
        self, chart: StitchChart | None, progress: StitchProgress | None = None
    ) -> None:
        """Show another chart, whole.

        Args:
            chart: The chart, or None to show nothing.
            progress: The stitches already done, kept and changed by the view.
                Defaults to nothing done.
        """
        self._chart = chart
        if chart is None:
            self._progress = None
        else:
            self._progress = progress or StitchProgress(chart)
        self._marking = None
        self._mark_from = None
        self._area = None
        self._active = None
        self._fabric = DEFAULT_FABRIC
        self._focused = None
        self._cursor = None
        self._cursor_shown = False
        self._rebuild()
        self._set_hovered(None)
        self.fit()

    def replace_chart(self, chart: StitchChart) -> None:
        """Take the same chart with other threads, keeping the view as it is.

        Args:
            chart: The chart; only brands and codes of its colors differ.
        """
        self._chart = chart

    def set_view_mode(self, mode: ViewMode) -> None:
        """Draw the cells in another mode, keeping zoom and position.

        Args:
            mode: The new view mode.
        """
        if mode is self._mode:
            return
        self._mode = mode
        self._rebuild()
        self.viewport().update()
        self.view_changed.emit()

    @property
    def fabric(self) -> str:
        """Name of the fabric color chosen."""
        return self._fabric

    def set_fabric(self, name: str) -> None:
        """Draw the fabric in another color, keeping zoom and position.

        Args:
            name: One of FABRICS; an unknown one is the default.
        """
        name = name if name in FABRICS else DEFAULT_FABRIC
        if name == self._fabric:
            return
        self._fabric = name
        self._rebuild()
        self.viewport().update()
        self.view_changed.emit()

    def set_active_color(self, index: int | None) -> None:
        """Fade the stitches of every other color to 20% opacity.

        Zoom, position and marking are unchanged.

        Args:
            index: Index of the active color, or None to show all colors.
        """
        if index == self._active:
            return
        self._active = index
        self._rebuild()
        self.viewport().update()
        self.view_changed.emit()

    def _is_dimmed(self, row: int, col: int) -> bool:
        """Whether a cell is a stitch of a color other than the active one."""
        chart, active = self._chart, self._active
        if chart is None or active is None:
            return False
        index = chart.cells[row][col]
        return index != active and not chart.colors[index].fabric

    def _rebuild(self) -> None:
        """Prepare the cell image and the symbol inks for the chart and mode."""
        chart = self._chart
        self._image = (
            QImage()
            if chart is None
            else chart_image(
                chart, self._mode, self._progress, self._active, self._fabric
            )
        )
        if chart is None:
            self._inks = []
        elif self._mode is ViewMode.SYMBOLS:
            self._inks = [QColor(DARK_INK) for _ in chart.colors]
        else:
            self._inks = [QColor(ink_for(c.rgb)) for c in chart.colors]
        self._glyphs = {}
        self._glyph_size = 0

    def fit(self) -> None:
        """Show the whole chart, and keep it in sight on resize."""
        self._focused = None
        self._fitted = True
        self._pending_center = None
        self._cell = self._fit_cell()
        self._update_bars()
        self.viewport().update()
        self.view_changed.emit()

    def go_to_next_missing(self) -> tuple[int, int] | None:
        """Put the ring on the next stitch to do and bring it into sight.

        The search starts after the stitch that has the ring, and looks only
        for the active color when there is one.

        Returns:
            Row and column of the stitch, or None when none is missing.
        """
        if self._progress is None:
            return None
        self._focused = self._progress.next_missing(self._focused, self._active)
        if self._focused is not None:
            # The arrows and Space go on from the stitch found.
            self._cursor = self._focused
            self._reveal(*self._focused)
        self.viewport().update()
        return self._focused

    def _reveal(self, row: int, col: int) -> None:
        """Center a cell that is not wholly in sight."""
        rect = self.cell_rect(row, col)
        view = QRectF(self.viewport().rect())
        if view.contains(rect):
            return
        middle = view.center()
        self.scroll_by(rect.center().x() - middle.x(), rect.center().y() - middle.y())
        self._fitted = False
        self.view_changed.emit()

    def _show_cursor(self, cell: tuple[int, int] | None = None) -> None:
        """Highlight a cell, bring it into sight and tell which one it is.

        Args:
            cell: The cell; None keeps the last one, or takes the middle one.
        """
        if self._chart is None:
            return
        if cell is None:
            cell = self._cursor
        if cell is None:
            cell = self._clamped_cell(QPointF(self.viewport().rect().center()))
        self._cursor, self._cursor_shown = cell, True
        self._keep_in_sight(*cell)
        self._hovered = cell
        self.hovered.emit(cell)
        self.viewport().update()

    def _keep_in_sight(self, row: int, col: int) -> None:
        """Scroll just enough to show a cell clear of the edge numbers."""
        rect = self.cell_rect(row, col)
        view = self.viewport().size()
        dx = min(0.0, rect.left() - MARGIN) or max(
            0.0, rect.right() - (view.width() - MARGIN)
        )
        dy = min(0.0, rect.top() - MARGIN) or max(
            0.0, rect.bottom() - (view.height() - MARGIN)
        )
        hbar, vbar = self.horizontalScrollBar(), self.verticalScrollBar()
        before = hbar.value(), vbar.value()
        self.scroll_by(dx, dy)
        if (hbar.value(), vbar.value()) != before:
            self._fitted = False
            self.view_changed.emit()

    def _move_cursor(self, rows: int, cols: int) -> None:
        """Move the highlight; the first press only shows where it is."""
        if self._chart is None:
            return
        if not self._cursor_shown or self._cursor is None:
            self._show_cursor()
            return
        row, col = self._cursor
        grid = self._chart.grid
        self._show_cursor(
            (
                min(max(row + rows, 0), grid.rows - 1),
                min(max(col + cols, 0), grid.cols - 1),
            )
        )

    def _mark_cursor(self) -> None:
        """Mark or unmark the highlighted cell, as one step."""
        if self._progress is None or self._marking is not None:
            return
        if not self._cursor_shown or self._cursor is None:
            self._show_cursor()
            return
        # The cell may have been scrolled away with the mouse.
        self._show_cursor()
        self._progress.begin_step()
        self._start_marking(*self._cursor)
        self._stop_marking()

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        """Highlight a cell when the chart is reached with Tab.

        Args:
            event: The focus event.
        """
        super().focusInEvent(event)
        if event.reason() in (
            Qt.FocusReason.TabFocusReason,
            Qt.FocusReason.BacktabFocusReason,
        ):
            self._show_cursor()

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        """Remove the highlight when the focus goes to another control.

        Args:
            event: The focus event.
        """
        super().focusOutEvent(event)
        if event.reason() not in (
            Qt.FocusReason.ActiveWindowFocusReason,
            Qt.FocusReason.PopupFocusReason,
        ):
            self._cursor_shown = False
            self.viewport().update()

    def zoom_by(self, factor: float, at: QPointF | None = None) -> None:
        """Zoom in (factor above 1) or out, within limits.

        Args:
            factor: How much to multiply the zoom by.
            at: Point of the view that stays still, such as the pointer;
                None keeps the middle of the view still.
        """
        if self._chart is None:
            return
        target = min(max(self._cell * factor, self._min_cell()), MAX_CELL)
        if math.isclose(target, self._cell):
            return
        self._pending_center = None
        anchor = at if at is not None else QPointF(self.viewport().rect().center())
        origin = self._origin()
        chart_x = (anchor.x() - origin.x()) / self._cell
        chart_y = (anchor.y() - origin.y()) / self._cell
        self._fitted = False
        self._cell = target
        self._update_bars()
        self.horizontalScrollBar().setValue(
            round(MARGIN + chart_x * target - anchor.x())
        )
        self.verticalScrollBar().setValue(round(MARGIN + chart_y * target - anchor.y()))
        self.viewport().update()
        self.view_changed.emit()

    def zoom_in(self) -> None:
        """Zoom in one step around the middle of the view."""
        self.zoom_by(ZOOM_STEP)

    def zoom_out(self) -> None:
        """Zoom out one step around the middle of the view."""
        self.zoom_by(1 / ZOOM_STEP)

    def scroll_by(self, dx: float, dy: float) -> None:
        """Move the chart, in screen pixels.

        Args:
            dx: How far to scroll right; negative scrolls left.
            dy: How far to scroll down; negative scrolls up.
        """
        self._pending_center = None
        hbar, vbar = self.horizontalScrollBar(), self.verticalScrollBar()
        hbar.setValue(hbar.value() + round(dx))
        vbar.setValue(vbar.value() + round(dy))

    def cell_at(self, point: QPointF) -> tuple[int, int] | None:
        """Return the cell at a point of the view.

        Args:
            point: Point in view coordinates.

        Returns:
            Row and column, counted from 0, or None outside the chart.
        """
        if self._chart is None:
            return None
        origin = self._origin()
        col = math.floor((point.x() - origin.x()) / self._cell)
        row = math.floor((point.y() - origin.y()) / self._cell)
        if 0 <= row < self._chart.grid.rows and 0 <= col < self._chart.grid.cols:
            return row, col
        return None

    def cell_rect(self, row: int, col: int) -> QRectF:
        """Return where a cell is drawn in the view.

        Args:
            row: Row, counted from 0.
            col: Column, counted from 0.

        Returns:
            The cell rectangle, in view coordinates.
        """
        origin = self._origin()
        return QRectF(
            origin.x() + col * self._cell,
            origin.y() + row * self._cell,
            self._cell,
            self._cell,
        )

    def _chart_size(self) -> tuple[float, float]:
        if self._chart is None:
            return 0.0, 0.0
        return self._chart.grid.cols * self._cell, self._chart.grid.rows * self._cell

    def _origin(self) -> QPointF:
        """Top-left corner of the chart, in view coordinates."""
        width, height = self._chart_size()
        view = self.viewport().size()
        if width + 2 * MARGIN <= view.width():
            x = (view.width() - width) / 2
        else:
            x = MARGIN - self.horizontalScrollBar().value()
        if height + 2 * MARGIN <= view.height():
            y = (view.height() - height) / 2
        else:
            y = MARGIN - self.verticalScrollBar().value()
        return QPointF(x, y)

    def _fit_cell(self) -> float:
        if self._chart is None:
            return 1.0
        view = self.viewport().size()
        fit = min(
            (view.width() - 2 * MARGIN) / self._chart.grid.cols,
            (view.height() - 2 * MARGIN) / self._chart.grid.rows,
        )
        return min(max(fit, 0.25), MAX_CELL)

    def _min_cell(self) -> float:
        return max(0.25, self._fit_cell() * MIN_FIT_SHARE)

    def _update_bars(self) -> None:
        width, height = self._chart_size()
        view = self.viewport().size()
        for bar, content, side in (
            (self.horizontalScrollBar(), width, view.width()),
            (self.verticalScrollBar(), height, view.height()),
        ):
            bar.setPageStep(max(side, 1))
            bar.setRange(0, max(0, math.ceil(content + 2 * MARGIN - side)))

    def scrollContentsBy(self, dx: int, dy: int) -> None:  # noqa: N802 (Qt name)
        """Repaint after the scroll bars move.

        Args:
            dx: Horizontal change, unused.
            dy: Vertical change, unused.
        """
        self.viewport().update()
        self.view_changed.emit()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the whole chart in sight until the person zooms.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        if self._fitted:
            self._cell = self._fit_cell()
        self._update_bars()
        self._center_on_pending()

    def viewportEvent(self, event: QEvent) -> bool:  # noqa: N802 (Qt name)
        """Zoom with a pinch on trackpads that send gestures.

        Args:
            event: An event of the view.

        Returns:
            Whether the event was handled.
        """
        if (
            isinstance(event, QNativeGestureEvent)
            and event.gestureType() == Qt.NativeGestureType.ZoomNativeGesture
        ):
            self.zoom_by(1 + event.value(), event.position())
            return True
        return super().viewportEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt name)
        """The wheel zooms, Shift scrolls sideways, a trackpad scrolls both ways.

        Args:
            event: The wheel event.
        """
        event.accept()
        angle = event.angleDelta()
        modifiers = event.modifiers()
        pixels = event.pixelDelta()
        wheel = (
            pixels.isNull()
            and angle.y() != 0
            and not modifiers & Qt.KeyboardModifier.ShiftModifier
        )
        if wheel or modifiers & Qt.KeyboardModifier.ControlModifier:
            amount = angle.y() or angle.x()
            if amount:
                self.zoom_by(ZOOM_STEP ** (amount / WHEEL_NOTCH), event.position())
            return
        dx: float
        dy: float
        if not pixels.isNull():
            dx, dy = -pixels.x(), -pixels.y()
        else:
            dx = -angle.x() / WHEEL_NOTCH * NOTCH_PIXELS
            dy = -angle.y() / WHEEL_NOTCH * NOTCH_PIXELS
        if modifiers & Qt.KeyboardModifier.ShiftModifier and not dx:
            # Some systems turn Shift and the wheel into a sideways wheel.
            dx, dy = dy, 0
        self.scroll_by(dx, dy)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        """Arrows move the highlighted cell, Space marks it, "+" and "-" zoom.

        Esc cancels an area being selected.

        Args:
            event: The key event.
        """
        key = event.key()
        if key == Qt.Key.Key_Escape and self._area is not None:
            self.cancel_area()
            event.accept()
        elif key in ARROW_STEPS:
            self._move_cursor(*ARROW_STEPS[Qt.Key(key)])
            event.accept()
        elif key == Qt.Key.Key_Space:
            if not event.isAutoRepeat():
                self._mark_cursor()
            event.accept()
        elif key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom_in()
        elif key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
            self.zoom_out()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Start dragging the chart with the right or the middle button.

        Args:
            event: The mouse event.
        """
        if event.button() in PAN_BUTTONS:
            self._drag_from = event.position().toPoint()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._progress is not None:
            modifiers = event.modifiers()
            if modifiers & Qt.KeyboardModifier.ShiftModifier:
                self._start_area(
                    event.position(),
                    unmark=bool(modifiers & Qt.KeyboardModifier.ControlModifier),
                )
                event.accept()
                return
            cell = self.cell_at(event.position())
            if self._cursor_shown:
                self._cursor_shown = False
                self.viewport().update()
            if cell is not None:
                self._cursor = cell
                # The click and the whole drag that follows are one step.
                self._progress.begin_step()
                self._start_marking(*cell)
                self._mark_from = event.position()
            event.accept()
            return
        super().mousePressEvent(event)

    def _clamped_cell(self, point: QPointF) -> tuple[int, int]:
        """The cell under a point, or the nearest cell of the chart."""
        chart = self._chart
        if chart is None:
            return 0, 0
        origin = self._origin()
        col = math.floor((point.x() - origin.x()) / self._cell)
        row = math.floor((point.y() - origin.y()) / self._cell)
        return (
            min(max(row, 0), chart.grid.rows - 1),
            min(max(col, 0), chart.grid.cols - 1),
        )

    def _start_area(self, point: QPointF, unmark: bool) -> None:
        """Begin selecting an area; nothing changes until the button is released."""
        if self._chart is None:
            return
        cell = self._clamped_cell(point)
        self._area = (cell, cell)
        self._area_unmark = unmark
        self.viewport().update()

    def cancel_area(self) -> None:
        """Drop the area being selected, changing nothing."""
        if self._area is not None:
            self._area = None
            self.viewport().update()

    def _area_corners(self) -> tuple[tuple[int, int], tuple[int, int]] | None:
        """Top-left and bottom-right cells of the area being selected."""
        if self._area is None:
            return None
        (r0, c0), (r1, c1) = self._area
        return (min(r0, r1), min(c0, c1)), (max(r0, r1), max(c0, c1))

    def _finish_area(self) -> None:
        """Apply the selected area and tell the others once."""
        corners, progress = self._area_corners(), self._progress
        unmark, active = self._area_unmark, self._active
        self._area = None
        self.viewport().update()
        if corners is None or progress is None:
            return
        changed = progress.set_area(*corners, not unmark, active)
        if not changed:
            return
        self._rebuild_pixels(changed)
        self.marked.emit()

    def _rebuild_pixels(self, cells: list[tuple[int, int]]) -> None:
        """Redraw many cells at once after their state changed."""
        chart, progress = self._chart, self._progress
        if chart is None or progress is None:
            return
        if len(cells) > REDRAW_ALL_ABOVE:
            # Faster than one pixel at a time for a large area.
            self._image = chart_image(
                chart, self._mode, progress, self._active, self._fabric
            )
            cells = []
        for row, col in cells:
            color = chart.colors[chart.cells[row][col]]
            r, g, b = cell_rgb(
                color,
                self._mode,
                progress.is_done(row, col),
                self._is_dimmed(row, col),
                self._fabric,
            )
            self._image.setPixelColor(col, row, QColor(r, g, b))
        self.viewport().update()

    def _start_marking(self, row: int, col: int) -> None:
        """Toggle the cell under the pointer; a drag repeats the new value."""
        progress = self._progress
        if progress is None:
            return
        value = progress.toggle(row, col, self._active)
        if value is None:
            return
        self._marking = value
        self._repaint_cell(row, col)
        self.marked.emit()

    def _repaint_cell(self, row: int, col: int) -> None:
        """Redraw one cell after its state changed."""
        chart, progress = self._chart, self._progress
        if chart is None or progress is None:
            return
        color = chart.colors[chart.cells[row][col]]
        r, g, b = cell_rgb(
            color,
            self._mode,
            progress.is_done(row, col),
            self._is_dimmed(row, col),
            self._fabric,
        )
        self._image.setPixelColor(col, row, QColor(r, g, b))
        self.viewport().update(
            self.cell_rect(row, col).toAlignedRect().adjusted(-2, -2, 2, 2)
        )

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Follow the pointer, and drag the chart while a drag button is down.

        Args:
            event: The mouse event.
        """
        point = event.position()
        if self._drag_from is not None:
            here = point.toPoint()
            self.scroll_by(
                self._drag_from.x() - here.x(), self._drag_from.y() - here.y()
            )
            self._drag_from = here
        cell = self.cell_at(point)
        if self._area is not None:
            self._area = (self._area[0], self._clamped_cell(point))
            self.viewport().update()
        self._mark_along(point)
        self._set_hovered(cell)
        super().mouseMoveEvent(event)

    def _mark_along(self, point: QPointF) -> None:
        """Apply the drag value to every stitch between the last point and this one.

        A fast pointer can jump over cells between two mouse events, so the
        path is walked in steps of at most half a cell.
        """
        start, progress, value = self._mark_from, self._progress, self._marking
        if start is None or progress is None or value is None:
            return
        steps = max(
            1,
            math.ceil(
                math.hypot(point.x() - start.x(), point.y() - start.y())
                / (self._cell / 2)
            ),
        )
        changed = False
        for i in range(1, steps + 1):
            t = i / steps
            here = QPointF(
                start.x() + (point.x() - start.x()) * t,
                start.y() + (point.y() - start.y()) * t,
            )
            cell = self.cell_at(here)
            if cell is not None and progress.set_done(*cell, value, self._active):
                self._repaint_cell(*cell)
                changed = True
        self._mark_from = point
        if changed:
            self.marked.emit()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        """Stop dragging the chart.

        Args:
            event: The mouse event.
        """
        if event.button() in PAN_BUTTONS:
            self._drag_from = None
            self.viewport().unsetCursor()
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            if self._area is not None:
                self._finish_area()
            self._stop_marking()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _stop_marking(self) -> None:
        """End the click or drag in progress, closing its step."""
        self._marking = None
        self._mark_from = None
        if self._progress is not None:
            self._progress.end_step()

    def undo(self) -> None:
        """Undo the last click, drag or area (RF47).

        A drag or an area still in progress ends first.
        """
        self.cancel_area()
        self._stop_marking()
        if self._progress is not None:
            self._show_changes(self._progress.undo())

    def redo(self) -> None:
        """Redo the last undone click, drag or area (RF47)."""
        self.cancel_area()
        self._stop_marking()
        if self._progress is not None:
            self._show_changes(self._progress.redo())

    def _show_changes(self, cells: list[tuple[int, int]]) -> None:
        """Redraw the cells an undo or redo changed and tell the others."""
        if cells:
            self._rebuild_pixels(cells)
            self.marked.emit()

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802 (Qt name)
        """Forget the cell under the pointer.

        Args:
            event: The leave event.
        """
        self._set_hovered(None)
        super().leaveEvent(event)

    def _set_hovered(self, cell: tuple[int, int] | None) -> None:
        if cell != self._hovered:
            self._hovered = cell
            self.hovered.emit(cell)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 (Qt name)
        """Paint the cells in sight, the grid, the symbols and the numbers.

        Args:
            event: The paint event.
        """
        painter = QPainter(self.viewport())
        painter.fillRect(self.viewport().rect(), QColor(BACKGROUND))
        chart = self._chart
        if chart is None:
            painter.end()
            return
        cols, rows = chart.grid.cols, chart.grid.rows
        cell = self._cell
        origin = self._origin()
        view = self.viewport().size()
        col0 = max(0, math.floor(-origin.x() / cell))
        col1 = min(cols, math.ceil((view.width() - origin.x()) / cell))
        row0 = max(0, math.floor(-origin.y() / cell))
        row1 = min(rows, math.ceil((view.height() - origin.y()) / cell))
        # Only the cells under the area to repaint, so that marking one
        # stitch does not redraw the whole view. The margin covers the lines.
        dirty = event.rect().adjusted(-3, -3, 3, 3)
        left = max(col0, math.floor((dirty.left() - origin.x()) / cell))
        right = min(col1, math.ceil((dirty.right() - origin.x()) / cell))
        top = max(row0, math.floor((dirty.top() - origin.y()) / cell))
        bottom = min(row1, math.ceil((dirty.bottom() - origin.y()) / cell))
        if left < right and top < bottom:
            painter.drawImage(
                QRectF(
                    origin.x() + left * cell,
                    origin.y() + top * cell,
                    (right - left) * cell,
                    (bottom - top) * cell,
                ),
                self._image,
                QRectF(left, top, right - left, bottom - top),
            )
            self._paint_stitches(painter, origin, (top, bottom), (left, right))
            self._paint_grid(painter, origin, (top, bottom), (left, right))
        self._paint_focus(painter)
        self._paint_cursor(painter)
        self._paint_area(painter, origin)
        self._paint_arrows(painter, origin)
        self._paint_numbers(painter, origin, (row0, row1), (col0, col1))
        painter.end()

    def _paint_grid(
        self,
        painter: QPainter,
        origin: QPointF,
        rows: tuple[int, int],
        cols: tuple[int, int],
    ) -> None:
        chart = self._chart
        if chart is None:
            return
        cell = self._cell
        n_rows, n_cols = chart.grid.rows, chart.grid.cols
        top, bottom = origin.y() + rows[0] * cell, origin.y() + rows[1] * cell
        left, right = origin.x() + cols[0] * cell, origin.x() + cols[1] * cell
        thin: list[QLineF] = []
        heavy: list[QLineF] = []
        if cell >= GRID_MIN_CELL or cell * NUMBER_EVERY >= HEAVY_MIN_STEP:
            for col in range(cols[0], cols[1] + 1):
                x = origin.x() + col * cell
                line = QLineF(x, top, x, bottom)
                if is_heavy_line(col, n_cols):
                    heavy.append(line)
                elif cell >= GRID_MIN_CELL:
                    thin.append(line)
            for row in range(rows[0], rows[1] + 1):
                y = origin.y() + row * cell
                line = QLineF(left, y, right, y)
                if is_heavy_line(row, n_rows):
                    heavy.append(line)
                elif cell >= GRID_MIN_CELL:
                    thin.append(line)
        painter.setPen(QPen(GRID_LINE, 0))
        painter.drawLines(thin)
        painter.setPen(QPen(HEAVY_LINE, 2))
        painter.drawLines(heavy)

    def _paint_focus(self, painter: QPainter) -> None:
        """The blue ring around the next stitch to do."""
        if self._focused is None:
            return
        rect = self.cell_rect(*self._focused)
        # Zoomed out, a ring the size of the cell could not be seen.
        grow = max(1.0, (FOCUS_MIN_PX - rect.width()) / 2)
        ring = rect.adjusted(-grow, -grow, grow, grow)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.drawRect(ring)
        painter.setPen(QPen(AREA_BLUE, 2))
        painter.drawRect(ring.adjusted(-2, -2, 2, 2))

    def _paint_cursor(self, painter: QPainter) -> None:
        """The highlight of the keyboard, dark and white to show on any color."""
        cell = self.cursor_cell
        if cell is None:
            return
        rect = self.cell_rect(*cell)
        grow = max(0.0, (FOCUS_MIN_PX - rect.width()) / 2)
        frame = rect.adjusted(-grow, -grow, grow, grow)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for color, width in (("#FFFFFF", 5), (CURSOR_INK, 3)):
            painter.setPen(QPen(QColor(color), width))
            painter.drawRect(frame)

    def _paint_area(self, painter: QPainter, origin: QPointF) -> None:
        """The area being selected, with the label of what it will do."""
        corners, chart, progress = self._area_corners(), self._chart, self._progress
        if corners is None or chart is None or progress is None:
            return
        (r0, c0), (r1, c1) = corners
        cell = self._cell
        rect = QRectF(
            origin.x() + c0 * cell,
            origin.y() + r0 * cell,
            (c1 - c0 + 1) * cell,
            (r1 - r0 + 1) * cell,
        )
        painter.fillRect(rect, AREA_FILL)
        pen = QPen(AREA_BLUE, 2)
        if self._area_unmark:
            pen.setStyle(Qt.PenStyle.DashLine)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # A white line beside the blue one, which fades on dark fabrics.
        painter.setPen(QPen(QColor("#FFFFFF"), 2))
        painter.drawRect(rect.adjusted(-2, -2, 2, 2))
        painter.setPen(pen)
        painter.drawRect(rect)
        count = len(
            progress.area_changes(*corners, not self._area_unmark, self._active)
        )
        name = None if self._active is None else chart.colors[self._active].name
        text = area_label(count, self._area_unmark, name)
        font = QFont(self.font())
        font.setPixelSize(scaled_px(self, 12))
        font.setBold(True)
        painter.setFont(font)
        width = painter.fontMetrics().horizontalAdvance(text) + 16
        top = rect.top() - AREA_LABEL_HEIGHT - 4
        if top < 0:
            top = rect.top() + 4
        label = QRectF(rect.left(), top, width, AREA_LABEL_HEIGHT)
        painter.fillRect(label, AREA_BLUE)
        painter.setPen(QColor("#FFFFFF"))
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, text)

    def _paint_arrows(self, painter: QPainter, origin: QPointF) -> None:
        """Small triangles on the four sides, pointing at the middle row and column."""
        chart = self._chart
        if chart is None:
            return
        width, height = self._chart_size()
        mid_x = origin.x() + width / 2
        mid_y = origin.y() + height / 2
        left, top = origin.x() - 2, origin.y() - 2
        right, bottom = origin.x() + width + 2, origin.y() + height + 2
        half = ARROW_SIZE * 0.8
        size = ARROW_SIZE
        triangles = [
            ((mid_x - half, top - size), (mid_x + half, top - size), (mid_x, top)),
            (
                (mid_x - half, bottom + size),
                (mid_x + half, bottom + size),
                (mid_x, bottom),
            ),
            ((left - size, mid_y - half), (left - size, mid_y + half), (left, mid_y)),
            (
                (right + size, mid_y - half),
                (right + size, mid_y + half),
                (right, mid_y),
            ),
        ]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(ARROW))
        for points in triangles:
            painter.drawPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        painter.setBrush(Qt.BrushStyle.NoBrush)

    def _paint_stitches(
        self,
        painter: QPainter,
        origin: QPointF,
        rows: tuple[int, int],
        cols: tuple[int, int],
    ) -> None:
        """A dark cross on each done stitch, the symbol on each of the others."""
        chart, progress = self._chart, self._progress
        if chart is None or progress is None:
            return
        cell = self._cell
        glyphs: dict[int, QPixmap] = {}
        if cell >= SYMBOL_MIN_CELL and self._mode is not ViewMode.ORIGINAL:
            glyphs = self._glyphs_for(painter)
        cross = None
        if cell >= GRID_MIN_CELL and progress.done_count:
            cross = self._cross_for(painter)
        if not glyphs and cross is None:
            return
        active = self._active
        faded = [
            active is not None and index != active and not color.fabric
            for index, color in enumerate(chart.colors)
        ]
        # A picture per cell is many times faster than drawing lines and text,
        # and the loop is kept small: it runs for tens of thousands of cells.
        is_done = progress.is_done
        draw = painter.drawPixmap
        left = origin.x()
        opaque = True
        for row in range(*rows):
            y = origin.y() + row * cell
            line = chart.cells[row]
            for col in range(*cols):
                index = line[col]
                mark = cross if is_done(row, col) else glyphs.get(index)
                if mark is None:
                    continue
                if faded[index] == opaque:
                    opaque = not opaque
                    painter.setOpacity(1.0 if opaque else DIM_OPACITY)
                draw(QPointF(left + col * cell, y), mark)
        painter.setOpacity(1.0)

    def _cross_for(self, painter: QPainter) -> QPixmap:
        """The picture of the cross over a done stitch, at the current zoom."""
        cell = self._cell
        if self._cross is not None and cell == self._cross_cell:
            return self._cross
        ratio = painter.device().devicePixelRatioF() or 1.0
        size = math.ceil(cell)
        pixmap = QPixmap(round(size * ratio), round(size * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        low, high = cell * DONE_INSET, cell * (1 - DONE_INSET)
        lines = [QLineF(low, high, high, low), QLineF(low, low, high, high)]
        width = max(1.0, cell * DONE_WIDTH)
        pens = [QPen(DONE_LINE, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)]
        if cell >= HALO_MIN_CELL:
            halo = QPen(
                DONE_HALO, width + 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap
            )
            pens.insert(0, halo)
        cross_painter = QPainter(pixmap)
        cross_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for pen in pens:
            cross_painter.setPen(pen)
            cross_painter.drawLines(lines)
        cross_painter.end()
        self._cross, self._cross_cell = pixmap, cell
        return pixmap

    def _glyphs_for(self, painter: QPainter) -> dict[int, QPixmap]:
        """One picture per color with its symbol, at the current zoom."""
        chart = self._chart
        size = math.ceil(self._cell)
        if chart is None or size == self._glyph_size:
            return self._glyphs
        ratio = painter.device().devicePixelRatioF() or 1.0
        font = QFont(self.font())
        font.setPixelSize(max(5, round(self._cell * 0.7)))
        glyphs: dict[int, QPixmap] = {}
        for index, color in enumerate(chart.colors):
            if color.fabric or not color.symbol:
                continue
            pixmap = QPixmap(round(size * ratio), round(size * ratio))
            pixmap.setDevicePixelRatio(ratio)
            pixmap.fill(Qt.GlobalColor.transparent)
            glyph_painter = QPainter(pixmap)
            glyph_painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            glyph_painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            glyph_painter.setFont(font)
            glyph_painter.setPen(self._inks[index])
            glyph_painter.drawText(
                QRectF(0, 0, self._cell, self._cell),
                Qt.AlignmentFlag.AlignCenter,
                color.symbol,
            )
            glyph_painter.end()
            glyphs[index] = pixmap
        self._glyphs = glyphs
        self._glyph_size = size
        return glyphs

    def _paint_numbers(
        self,
        painter: QPainter,
        origin: QPointF,
        rows: tuple[int, int],
        cols: tuple[int, int],
    ) -> None:
        """Number the rows on the left and the columns on top.

        The numbers sit next to the chart; when the chart is scrolled past
        an edge they stay on that edge of the view, over a band.
        """
        cell = self._cell
        font = QFont(self.font())
        font.setPixelSize(scaled_px(self, 12))
        painter.setFont(font)
        band = QColor(BACKGROUND)
        band.setAlpha(255)
        view = self.viewport().size()

        top = origin.y() - NUMBER_GAP - NUMBER_HEIGHT
        if top < 2:
            top = 2
            painter.fillRect(QRectF(0, 0, view.width(), top + NUMBER_HEIGHT + 2), band)
        left = origin.x() - NUMBER_GAP - NUMBER_WIDTH
        if left < 2:
            left = 2
            painter.fillRect(QRectF(0, 0, left + NUMBER_WIDTH + 2, view.height()), band)

        painter.setPen(QColor(MUTED))
        metrics = painter.fontMetrics()
        last_right = -math.inf
        for number in edge_numbers(self._chart.grid.cols if self._chart else 0):
            col = number - 1
            if not cols[0] <= col < cols[1]:
                continue
            width = metrics.horizontalAdvance(str(number)) + 4
            center = origin.x() + (col + 0.5) * cell
            if center - width / 2 < last_right or center < left + NUMBER_WIDTH:
                continue
            painter.drawText(
                QRectF(center - width / 2, top, width, NUMBER_HEIGHT),
                Qt.AlignmentFlag.AlignCenter,
                str(number),
            )
            last_right = center + width / 2
        last_bottom = -math.inf
        for number in edge_numbers(self._chart.grid.rows if self._chart else 0):
            row = number - 1
            if not rows[0] <= row < rows[1]:
                continue
            middle = origin.y() + (row + 0.5) * cell
            if middle - NUMBER_HEIGHT / 2 < last_bottom or middle < top + NUMBER_HEIGHT:
                continue
            painter.drawText(
                QRectF(left, middle - NUMBER_HEIGHT / 2, NUMBER_WIDTH, NUMBER_HEIGHT),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                str(number),
            )
            last_bottom = middle + NUMBER_HEIGHT / 2
