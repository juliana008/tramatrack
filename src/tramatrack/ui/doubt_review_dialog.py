"""Window to check the cells whose color is not sure (RF53).

It follows the "Pontos a conferir" panel of the approved prototype: the
chart with an amber ring on each cell in doubt, a button per cell, and a
card to try the colors of the list on the cell before confirming one.
"""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPen,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QGraphicsPolygonItem,
    QGraphicsScene,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.chart_import import ChartImage
from tramatrack.domain.color_list import ColorGroup, ColorList, DoubtfulCell
from tramatrack.domain.grid import Grid
from tramatrack.ui.cards import make_scroll
from tramatrack.ui.chart_view import ink_for
from tramatrack.ui.grid_preview import chart_pixmap
from tramatrack.ui.style import FOCUS, MUTED, SURFACE, TEXT
from tramatrack.ui.widgets import make_button, make_label
from tramatrack.ui.zoom_view import ZoomButtons, ZoomView

AMBER = QColor("#A66300")
"""Ring of a cell still to check, as in the prototype."""
RING_LIGHT = QColor(SURFACE)
RING_CURRENT = QColor(TEXT)
PANEL_WIDTH = 400
SWATCHES_PER_ROW = 7
SWATCH_BUTTON_PX = 38
FABRIC_NAME = "Tecido"


def color_label(group: ColorGroup) -> str:
    """Name of a color as the review shows it: "Tecido" for the fabric.

    Args:
        group: The color.

    Returns:
        Its name.
    """
    return FABRIC_NAME if group.fabric else group.name


def point_label(cell: DoubtfulCell) -> str:
    """Short name of a cell, like "L10 · C15", with a check once confirmed.

    Args:
        cell: The cell in doubt.

    Returns:
        The label of its button.
    """
    mark = "✓ " if cell.checked else ""
    return f"{mark}L{cell.row + 1} · C{cell.col + 1}"


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


class DoubtPreview(ZoomView):
    """The chart, with the cells in doubt marked, to zoom into."""

    cell_clicked = Signal(int)
    """Emitted with the position of the cell in doubt the person clicked."""

    def __init__(self, chart: ChartImage, grid: Grid) -> None:
        """Show the chart.

        Args:
            chart: The chart image.
            grid: Where the cells lie on the chart.
        """
        super().__init__()
        self._grid = grid
        scene = QGraphicsScene(self)
        self.setScene(scene)
        scene.addPixmap(chart_pixmap(chart))
        scene.setSceneRect(QRectF(0, 0, chart.width, chart.height))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._marks: list[QGraphicsPolygonItem] = []
        self._cells: list[QPolygonF] = []

    def show_cells(
        self,
        cells: tuple[DoubtfulCell, ...],
        fills: dict[int, tuple[int, int, int]],
        current: int,
    ) -> None:
        """Mark the cells in doubt.

        Args:
            cells: The cells in doubt.
            fills: Color to paint over some cells, by position in cells.
            current: Position of the cell being checked, or -1.
        """
        scene = self.scene()
        for item in self._marks:
            scene.removeItem(item)
        self._marks = []
        self._cells = []
        for index, cell in enumerate(cells):
            polygon = QPolygonF(
                [QPointF(x, y) for x, y in self._grid.cell_corners(cell.row, cell.col)]
            )
            self._cells.append(polygon)
            fill = fills.get(index)
            if fill is not None:
                self._add(polygon, Qt.PenStyle.NoPen, QColor(*fill), 0)
            if index == current:
                self._ring(polygon, RING_CURRENT, 10)
            elif not cell.checked:
                self._ring(polygon, AMBER, 8)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        """Pick the cell in doubt under the pointer."""
        if event.button() == Qt.MouseButton.LeftButton:
            point = self.mapToScene(event.position().toPoint())
            for index, polygon in enumerate(self._cells):
                if self._near(polygon, point):
                    self.cell_clicked.emit(index)
                    return
        super().mousePressEvent(event)

    def show_cell(self, index: int) -> None:
        """Bring a cell in doubt into sight when the view is zoomed in.

        Args:
            index: Position of the cell in the list shown.
        """
        if not self.fitted and 0 <= index < len(self._cells):
            self.centerOn(self._cells[index].boundingRect().center())

    def _near(self, polygon: QPolygonF, point: QPointF) -> bool:
        # Small cells are hard to hit, so the ring around them counts too.
        reach = 6 / max(self.transform().m11(), 1e-6)
        return (
            polygon.boundingRect()
            .adjusted(-reach, -reach, reach, reach)
            .contains(point)
        )

    def _ring(self, polygon: QPolygonF, color: QColor, width: int) -> None:
        self._add(polygon, color, None, width)
        self._add(polygon, RING_LIGHT, None, width // 2)

    def _add(
        self,
        polygon: QPolygonF,
        pen: QColor | Qt.PenStyle,
        brush: QColor | None,
        width: int,
    ) -> None:
        item = QGraphicsPolygonItem(polygon)
        if isinstance(pen, QColor):
            line = QPen(pen, width)
            line.setCosmetic(True)
            line.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
            item.setPen(line)
        else:
            item.setPen(QPen(pen))
        item.setBrush(QBrush(brush) if brush is not None else QBrush())
        self.scene().addItem(item)
        self._marks.append(item)


class DoubtReviewDialog(QDialog):
    """Check, one by one, the cells whose color the app is not sure of."""

    cell_confirmed = Signal(int, int, int)
    """Emitted with the row and column of a cell and the position of its color."""

    all_accepted = Signal()
    """Emitted when the person accepts the color found for every cell left."""

    def __init__(
        self,
        chart: ChartImage,
        grid: Grid,
        colors: ColorList,
        parent: QWidget | None = None,
        *,
        symbols: bool = False,
    ) -> None:
        """Build the chart preview and the "Pontos a conferir" panel.

        Args:
            chart: The chart image.
            grid: Where the cells lie on the chart.
            colors: The colors of the chart, with the cells in doubt.
            parent: Window the dialog belongs to.
            symbols: Whether the color samples also show the symbol of the
                color.
        """
        super().__init__(parent)
        self._symbols = symbols
        self.setWindowTitle("Conferir pontos")
        self.resize(1180, 720)
        self._colors = colors
        self._tests: dict[tuple[int, int], int] = {}
        self._advance = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.preview = DoubtPreview(chart, grid)
        self.preview.setAccessibleName("Prévia do gráfico com os pontos a conferir")
        self.preview.cell_clicked.connect(self._select)
        chart_side = QVBoxLayout()
        chart_side.setContentsMargins(16, 12, 16, 12)
        zoom_row = QHBoxLayout()
        zoom_row.addWidget(
            make_label(
                "A roda do mouse dá zoom; arraste com o botão direito para mover.",
                "hint",
            )
        )
        zoom_row.addStretch(1)
        self.zoom_buttons = ZoomButtons(self.preview)
        zoom_row.addWidget(self.zoom_buttons)
        chart_side.addLayout(zoom_row)
        chart_side.addWidget(self.preview, 1)
        body.addLayout(chart_side, 1)
        body.addWidget(self._build_panel())
        layout.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("reviewFooter")
        footer_row = QHBoxLayout(footer)
        footer_row.setContentsMargins(24, 14, 24, 14)
        footer_row.addStretch(1)
        self.close_button = make_button("Fechar")
        self.close_button.clicked.connect(self.accept)
        footer_row.addWidget(self.close_button)
        layout.addWidget(footer)

        cells = colors.doubtful_cells
        self._current = self._first_pending(cells)
        self._refresh()

    @property
    def current(self) -> int:
        """Position of the cell being checked, or -1 when none is."""
        return self._current

    def show_colors(self, colors: ColorList) -> None:
        """Take the list after a confirmation and go on to the next cell.

        Args:
            colors: The colors with the confirmed cell.
        """
        self._colors = colors
        if self._advance:
            self._advance = False
            self._current = self._first_pending(colors.doubtful_cells)
        self._refresh()

    def tested(self) -> int:
        """Position in the list of the color tried on the current cell."""
        cell = self._cell()
        if cell is None:
            return -1
        return self._tests.get((cell.row, cell.col), cell.chosen)

    def _build_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("reviewPanel")
        column = QVBoxLayout(panel)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(12)

        # The count goes under the title: side by side they cut it off.
        self.title = make_label("Pontos a conferir", "panel-heading")
        self.title.setWordWrap(True)
        column.addWidget(self.title)
        self.progress = make_label("", "hint")
        column.addWidget(self.progress)

        self.accept_all_button = make_button("Aceitar todos")
        self.accept_all_button.setToolTip(
            "Confirma de uma vez a cor sugerida em todos os pontos que faltam."
        )
        self.accept_all_button.clicked.connect(self._accept_all)
        column.addWidget(self.accept_all_button)

        self.points = QListWidget()
        self.points.setObjectName("doubtPoints")
        self.points.setAccessibleName("Escolher o ponto a conferir")
        self.points.setViewMode(QListView.ViewMode.ListMode)
        self.points.setFlow(QListView.Flow.LeftToRight)
        self.points.setWrapping(True)
        self.points.setResizeMode(QListView.ResizeMode.Adjust)
        self.points.setSpacing(3)
        self.points.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.points.setMinimumHeight(124)
        self.points.setMaximumHeight(124)
        self.points.currentRowChanged.connect(self._point_picked)
        column.addWidget(self.points)

        self.card = QFrame()
        self.card.setObjectName("reviewCard")
        card = QVBoxLayout(self.card)
        card.setContentsMargins(14, 14, 14, 14)
        card.setSpacing(12)
        self.where = make_label("", "summary")
        card.addWidget(self.where)
        testing = QHBoxLayout()
        testing.setSpacing(12)
        self.test_swatch = QLabel()
        self.test_swatch.setFixedSize(40, 40)
        self.test_swatch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        testing.addWidget(self.test_swatch)
        self.test_text = QLabel()
        self.test_text.setTextFormat(Qt.TextFormat.RichText)
        self.test_text.setWordWrap(True)
        testing.addWidget(self.test_text, 1)
        self.confirm_button = make_button("Confirmar", "primary")
        self.confirm_button.clicked.connect(self._confirm)
        testing.addWidget(self.confirm_button)
        card.addLayout(testing)
        try_row = QHBoxLayout()
        try_row.addWidget(make_label("Teste outra cor e veja como fica:", "hint"))
        try_row.addStretch(1)
        self.reset_button = make_button("Voltar à sugestão", "link-quiet")
        self.reset_button.clicked.connect(self._reset)
        try_row.addWidget(self.reset_button)
        card.addLayout(try_row)
        self.swatch_grid = QGridLayout()
        self.swatch_grid.setSpacing(8)
        card.addLayout(self.swatch_grid)
        self.swatches: list[QPushButton] = []
        column.addWidget(self.card)

        self.done_box = QFrame()
        self.done_box.setObjectName("reviewDone")
        done = QHBoxLayout(self.done_box)
        done.setContentsMargins(14, 14, 14, 14)
        done.addWidget(make_label("✓ Todos conferidos."))
        done.addStretch(1)
        self.restart_button = make_button("Rever", "link-quiet")
        self.restart_button.clicked.connect(self._restart)
        done.addWidget(self.restart_button)
        column.addWidget(self.done_box)
        column.addStretch(1)
        # With many colors or large text the panel is taller than the screen.
        scroll = make_scroll(panel)
        scroll.setFixedWidth(PANEL_WIDTH)
        return scroll

    def _cell(self) -> DoubtfulCell | None:
        cells = self._colors.doubtful_cells
        return cells[self._current] if 0 <= self._current < len(cells) else None

    @staticmethod
    def _first_pending(cells: tuple[DoubtfulCell, ...]) -> int:
        return next((i for i, cell in enumerate(cells) if not cell.checked), -1)

    def _refresh(self) -> None:
        cells = self._colors.doubtful_cells
        groups = self._colors.groups
        done = sum(cell.checked for cell in cells)
        self.progress.setText(f"{done} de {len(cells)} conferidos")

        self.points.blockSignals(True)
        self.points.clear()
        for index, point in enumerate(cells):
            item = QListWidgetItem(point_label(point))
            item.setData(Qt.ItemDataRole.AccessibleTextRole, self._where(point))
            if point.checked:
                item.setForeground(QColor("#2F5A38"))
                item.setBackground(QColor("#EEF3EE"))
            else:
                item.setForeground(QColor("#8A5A00"))
                item.setBackground(QColor("#FFFFFF"))
            self.points.addItem(item)
            if index == self._current:
                item.setSelected(True)
        self.points.setCurrentRow(self._current)
        self.points.blockSignals(False)

        cell = self._cell()
        self.accept_all_button.setVisible(cell is not None)
        self.card.setVisible(cell is not None)
        self.done_box.setVisible(cell is None)
        fills = {
            index: groups[item.chosen].rgb
            for index, item in enumerate(cells)
            if item.checked
        }
        if cell is not None:
            tested = self.tested()
            fills[self._current] = groups[tested].rgb
            self._show_card(cell, tested)
        self.preview.show_cells(cells, fills, self._current)
        self.preview.show_cell(self._current)

    def _where(self, cell: DoubtfulCell) -> str:
        text = f"Linha {cell.row + 1}, coluna {cell.col + 1}"
        return f"{text} · conferido" if cell.checked else text

    def _show_card(self, cell: DoubtfulCell, tested: int) -> None:
        groups = self._colors.groups
        group = groups[tested]
        self.where.setText(self._where(cell))
        self.test_swatch.setText(self._symbol(group))
        self.test_swatch.setStyleSheet(
            f"background: {_hex(group.rgb)}; border-radius: 8px;"
            f" color: {ink_for(group.rgb)}; font-size: 20px;"
            " border: 1px solid rgba(46, 42, 38, 0.25);"
        )
        tag = (
            f' <span style="color: {MUTED};">(sugestão do app)</span>'
            if tested == cell.group
            else ""
        )
        self.test_text.setText(
            f"Testando no gráfico<br><b>{color_label(group)}</b>{tag}"
        )
        self.reset_button.setVisible(tested != cell.group)
        self._show_swatches(tested)

    def _symbol(self, group: ColorGroup) -> str:
        """Symbol written on the sample of a color; the fabric has none."""
        return group.symbol if self._symbols and not group.fabric else ""

    def _show_swatches(self, tested: int) -> None:
        groups = self._colors.groups
        if len(self.swatches) != len(groups):
            for button in self.swatches:
                self.swatch_grid.removeWidget(button)
                button.deleteLater()
            self.swatches = []
            for index in range(len(groups)):
                button = QPushButton()
                button.setProperty("role", "swatch")
                button.setFixedSize(SWATCH_BUTTON_PX, SWATCH_BUTTON_PX)
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(self._swatch_clicked)
                self.swatch_grid.addWidget(
                    button, index // SWATCHES_PER_ROW, index % SWATCHES_PER_ROW
                )
                self.swatches.append(button)
        for index, (button, group) in enumerate(
            zip(self.swatches, groups, strict=True)
        ):
            name = color_label(group)
            button.setAccessibleName(f"Testar {name}")
            button.setToolTip(name)
            button.setText(self._symbol(group))
            on = index == tested
            border = f"3px solid {FOCUS}" if on else "1px solid rgba(46, 42, 38, 0.25)"
            button.setStyleSheet(
                f"background: {_hex(group.rgb)}; color: {ink_for(group.rgb)};"
                f" border: {border}; border-radius: 8px; padding: 0;"
                f" min-height: {SWATCH_BUTTON_PX}px; max-height: {SWATCH_BUTTON_PX}px;"
            )
            button.setChecked(on)

    def _select(self, index: int) -> None:
        self._current = index
        self._refresh()

    def _point_picked(self, row: int) -> None:
        if row >= 0:
            self._select(row)

    def _swatch_clicked(self) -> None:
        cell = self._cell()
        sender = self.sender()
        if cell is None or not isinstance(sender, QPushButton):
            return
        self._tests[(cell.row, cell.col)] = self.swatches.index(sender)
        self._refresh()

    def _reset(self) -> None:
        cell = self._cell()
        if cell is not None:
            self._tests[(cell.row, cell.col)] = cell.group
            self._refresh()

    def _confirm(self) -> None:
        cell = self._cell()
        if cell is None:
            return
        tested = self.tested()
        self._tests.pop((cell.row, cell.col), None)
        self._advance = True
        self.cell_confirmed.emit(cell.row, cell.col, tested)

    def _accept_all(self) -> None:
        self._tests.clear()
        self._advance = True
        self.all_accepted.emit()

    def _restart(self) -> None:
        if self._colors.doubtful_cells:
            self._select(0)
