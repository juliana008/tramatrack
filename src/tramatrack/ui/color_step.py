"""Cores step of the import: the colors found and their sensitivity (RF10).

A notice leads to the cells whose color is not sure (RF53).
"""

from collections.abc import Callable
from functools import partial

from PySide6.QtCore import (
    QEvent,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QRectF,
    QSize,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QKeyEvent,
    QPainter,
    QPen,
    QPixmap,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QBoxLayout,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QSlider,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.color_list import ColorGroup, ColorList
from tramatrack.domain.colors import (
    DEFAULT_SENSITIVITY,
    MAX_SENSITIVITY,
    MIN_SENSITIVITY,
    Rgb,
    Sensitivity,
)
from tramatrack.ui.color_preview import ColorGridPreview
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.style import MUTED, TEXT
from tramatrack.ui.symbol_picker import SymbolPicker
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import make_button, make_label
from tramatrack.ui.zoom_view import ZoomButtons

SWATCH_PX = 32
PREVIEW_MIN_PX = 260
ROW_PX = 54
NOTED_ROW_PX = 66
"""Height of a row with two notes under the thread."""
(
    COL_SELECT,
    COL_COLOR,
    COL_SYMBOL,
    COL_NAME,
    COL_LINE,
    COL_FABRIC,
    COL_SPLIT,
    COL_POINTS,
) = range(8)
SPLIT_WIDTH = 92
"""Narrowest the column of "Separar" gets; it grows with the button."""
CELL_PADDING = 16
"""Room the style sheet keeps on each side of a cell."""
LINE_WIDTH = 240
"""Wide enough for "equivalente sugerido: DMC B5200"."""
NO_LINE = "—"
SUGGESTION = "sugestão"
NOTE_ROLE = Qt.ItemDataRole.UserRole
"""The small word written under the thread of a color."""

SYMBOL_FONT = QFont()
SYMBOL_FONT.setFamilies(["Segoe UI Symbol", "DejaVu Sans", "Noto Sans Symbols2"])
SYMBOL_FONT.setPixelSize(18)
MERGE_HINT = "Marque as cores que são a mesma linha."
EXACT_NOTE = "Cores lidas direto do arquivo"
SWATCH_BORDER = QColor(46, 42, 38, 51)
HIGHLIGHT_ROW = QColor(160, 74, 40, 38)
"""Background of the rows whose colors stand out in the preview."""


def swatch_icon(rgb: Rgb) -> QIcon:
    """Draw a small square of a color, with a thin border.

    Args:
        rgb: The color.

    Returns:
        The square as an icon.
    """
    pixmap = QPixmap(SWATCH_PX, SWATCH_PX)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(SWATCH_BORDER, 1))
    painter.setBrush(QColor(*rgb))
    painter.drawRoundedRect(QRectF(0.5, 0.5, SWATCH_PX - 1, SWATCH_PX - 1), 6, 6)
    painter.end()
    return QIcon(pixmap)


def points_text(count: int, halves: int) -> str:
    """Write the stitches of a color, with its half stitches when it has any.

    Args:
        count: Number of whole stitches.
        halves: Number of half stitches (RF17).

    Returns:
        For example "112 pontos" or "112 pontos · 6 meios pontos".
    """
    text = plural(count, "ponto", "pontos")
    if halves:
        return f"{text} · {plural(halves, 'meio ponto', 'meios pontos')}"
    return text


def plural(count: int, one: str, many: str) -> str:
    """Write a count with the word that agrees with it.

    Args:
        count: How many.
        one: The word for one.
        many: The word for more than one, or none.

    Returns:
        For example "1 cor" or "6 cores".
    """
    return f"{count} {one if count == 1 else many}"


def _pair_key(first: ColorGroup, second: ColorGroup) -> frozenset[tuple[int, ...]]:
    """Identify a pair of colors by the colors found they stand for."""
    return frozenset((first.sources, second.sources))


def _centered(widget: QWidget) -> QWidget:
    holder = QWidget()
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.addStretch(1)
    row.addWidget(widget)
    row.addStretch(1)
    return holder


class _RowBackground(QStyledItemDelegate):
    """Paint the background of a cell, which the style sheet would leave out."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        brush = index.data(Qt.ItemDataRole.BackgroundRole)
        if isinstance(brush, QBrush):
            painter.fillRect(option.rect, brush)
        super().paint(painter, option, index)


class LineDelegate(_RowBackground):
    """Write the thread of a color and, under it, the notes it has."""

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        """Paint the cell, with the notes under its text when it has any.

        Args:
            painter: Where to paint.
            option: How the cell looks.
            index: The cell.
        """
        note = index.data(NOTE_ROLE)
        if not note:
            super().paint(painter, option, index)
            return
        painter.save()
        brush = index.data(Qt.ItemDataRole.BackgroundRole)
        if isinstance(brush, QBrush):
            painter.fillRect(option.rect, brush)
        # The table draws the cell without text, so it keeps the row line.
        empty = QStyleOptionViewItem(option)
        self.initStyleOption(empty, index)
        empty.text = ""
        table = self.parent()
        assert isinstance(table, QTableWidget)
        table.style().drawControl(
            QStyle.ControlElement.CE_ItemViewItem, empty, painter, table
        )
        area = option.rect.adjusted(16, 0, -16, 0)
        # The thread and each note take an equal share of the row.
        lines = str(note).split("\n")
        share = area.height() / (len(lines) + 1)
        half = area.height() - round(share)
        left = Qt.AlignmentFlag.AlignLeft
        font = QFont(option.font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(TEXT))
        painter.drawText(
            area.adjusted(0, 0, 0, -half),
            left | Qt.AlignmentFlag.AlignBottom,
            index.data(Qt.ItemDataRole.DisplayRole),
        )
        font = QFont(option.font)
        if font.pixelSize() > 0:
            font.setPixelSize(round(font.pixelSize() * 13 / 15))
        painter.setFont(font)
        painter.setPen(QColor(MUTED))
        top = area.top() + round(share)
        for number, line in enumerate(lines):
            painter.drawText(
                QRectF(area.left(), top + number * share, area.width(), share),
                left
                | (
                    Qt.AlignmentFlag.AlignTop
                    if len(lines) == 1
                    else Qt.AlignmentFlag.AlignVCenter
                ),
                painter.fontMetrics().elidedText(
                    line, Qt.TextElideMode.ElideRight, area.width()
                ),
            )
        painter.restore()


class ColorStep(QWidget):
    """The colors found on the chart, with the slider to find more or fewer."""

    sensitivity_changed = Signal(int)
    """Emitted with the new sensitivity level once the person lets go."""

    merge_requested = Signal(list)
    """Emitted with the positions of the colors the person wants as one."""

    split_requested = Signal(int)
    """Emitted with the position of a merged color to give back as parts."""

    rename_requested = Signal(int, str)
    """Emitted with the position of a color and the name the person typed."""

    fabric_requested = Signal(int, bool)
    """Emitted with the position of a color and whether it is the fabric."""

    symbol_requested = Signal(int, str)
    """Emitted with the position of a color and the symbol picked for it."""

    undo_requested = Signal()
    """Emitted when the person clicks "Desfazer" on the notice."""

    review_requested = Signal()
    """Emitted when the person asks to check the cells in doubt (RF53)."""

    line_requested = Signal(int)
    """Emitted with the position of a color whose thread the person wants to
    change (RF20)."""

    def __init__(self) -> None:
        """Build the heading, the sensitivity slider and the color list."""
        super().__init__()
        self._equivalent: Callable[[str, str], str] = lambda brand, code: ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.addWidget(make_label("Confira as cores encontradas", "heading"))
        subtitle = make_label(
            "Clique no nome para renomear. Marque duas ou mais cores para juntá-las.",
            "muted",
        )
        subtitle.setWordWrap(True)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.summary = make_label("", "summary")
        header.addWidget(self.summary)
        layout.addLayout(header)

        self.doubt_notice = QFrame()
        self.doubt_notice.setObjectName("doubtNotice")
        self.doubt_notice.setAccessibleName("Aviso")
        notice = QHBoxLayout(self.doubt_notice)
        notice.setContentsMargins(16, 10, 16, 10)
        notice.setSpacing(12)
        self.doubt_icon = make_label("ⓘ", "note-icon")
        notice.addWidget(self.doubt_icon)
        self.doubt_text = make_label("")
        notice.addWidget(self.doubt_text, 1)
        self.review_button = make_button("Conferir pontos", "note")
        self.review_button.clicked.connect(self.review_requested)
        notice.addWidget(self.review_button)
        self.doubt_notice.hide()
        layout.addWidget(self.doubt_notice)

        self.legend_notice = QFrame()
        self.legend_notice.setObjectName("legendNotice")
        self.legend_notice.setAccessibleName("Aviso da legenda")
        legend_row = QHBoxLayout(self.legend_notice)
        legend_row.setContentsMargins(16, 10, 16, 10)
        legend_row.setSpacing(12)
        legend_row.addWidget(make_label("ⓘ", "note-icon"))
        self.legend_text = make_label("")
        self.legend_text.setWordWrap(True)
        legend_row.addWidget(self.legend_text, 1)
        self.legend_ok_button = make_button("Entendi", "note")
        self.legend_ok_button.clicked.connect(self._legend_understood)
        legend_row.addWidget(self.legend_ok_button)
        self.legend_notice.hide()
        self._legend_dismissed = ""
        layout.addWidget(self.legend_notice)

        self.similar_notice = QFrame()
        self.similar_notice.setObjectName("similarNotice")
        self.similar_notice.setAccessibleName("Aviso de cores parecidas")
        similar_row = QHBoxLayout(self.similar_notice)
        similar_row.setContentsMargins(16, 10, 16, 10)
        similar_row.setSpacing(12)
        similar_row.addWidget(make_label("ⓘ", "note-icon"))
        self.similar_text = make_label("")
        self.similar_text.setWordWrap(True)
        similar_row.addWidget(self.similar_text, 1)
        self.similar_merge_button = make_button("Juntar as duas", "note")
        self.similar_merge_button.clicked.connect(self._merge_similar)
        similar_row.addWidget(self.similar_merge_button)
        self.similar_keep_button = make_button("Manter separadas")
        self.similar_keep_button.clicked.connect(self._keep_similar)
        similar_row.addWidget(self.similar_keep_button)
        self.similar_notice.hide()
        self._similar_kept: set[frozenset[tuple[int, ...]]] = set()
        self._similar_rows: tuple[int, int] | None = None
        layout.addWidget(self.similar_notice)

        controls = self._controls = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        controls.setSpacing(12)
        self.merge_button = make_button("Juntar cores")
        self.merge_button.setEnabled(False)
        controls.addWidget(self.merge_button)
        self.merge_hint = make_label(MERGE_HINT, "hint")
        controls.addWidget(self.merge_hint)
        controls.addStretch(1)
        self.exact_note = make_label(EXACT_NOTE, "hint")
        self.exact_note.hide()
        controls.addWidget(self.exact_note)
        self.sensitivity_controls = QWidget()
        sensitivity_row = QHBoxLayout(self.sensitivity_controls)
        sensitivity_row.setContentsMargins(0, 0, 0, 0)
        sensitivity_row.setSpacing(12)
        sensitivity_row.addWidget(make_label("Sensibilidade", "summary"))
        sensitivity_row.addSpacing(8)
        sensitivity_row.addWidget(make_label("Menos cores", "hint"))
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(MIN_SENSITIVITY, MAX_SENSITIVITY)
        self.slider.setValue(DEFAULT_SENSITIVITY)
        self.slider.setPageStep(1)
        self.slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.slider.setTickInterval(1)
        self.slider.setFixedWidth(220)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.setAccessibleName("Sensibilidade das cores")
        self.slider.setToolTip(
            "Mais cores separa tons parecidos; menos cores junta tons parecidos."
        )
        self.fewer_button = make_button("−", "step")
        self.more_button = make_button("+", "step")
        for button, step, text in (
            (self.fewer_button, -1, "Menos cores"),
            (self.more_button, 1, "Mais cores"),
        ):
            button.setAccessibleName(text)
            button.setToolTip(text)
            button.clicked.connect(partial(self._step_sensitivity, step))
        sensitivity_row.addWidget(self.fewer_button)
        sensitivity_row.addWidget(self.slider)
        sensitivity_row.addWidget(self.more_button)
        sensitivity_row.addWidget(make_label("Mais cores", "hint"))
        controls.addWidget(self.sensitivity_controls)
        layout.addLayout(controls)

        self.table = QTableWidget(0, 8)
        self.table.setObjectName("colorTable")
        self.table.setHorizontalHeaderLabels(
            ["", "COR", "SÍMBOLO", "NOME", "LINHA", "TECIDO", "", "PONTOS"]
        )
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ROW_PX)
        header_view = self.table.horizontalHeader()
        fixed = QHeaderView.ResizeMode.Fixed
        header_view.setSectionResizeMode(COL_SELECT, fixed)
        header_view.setSectionResizeMode(COL_COLOR, fixed)
        header_view.setSectionResizeMode(COL_SYMBOL, fixed)
        header_view.setSectionResizeMode(COL_NAME, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(COL_LINE, fixed)
        header_view.setSectionResizeMode(COL_FABRIC, fixed)
        header_view.setSectionResizeMode(COL_SPLIT, fixed)
        header_view.setSectionResizeMode(COL_POINTS, fixed)
        header_view.resizeSection(COL_SELECT, 56)
        header_view.resizeSection(COL_COLOR, 64)
        header_view.resizeSection(COL_SYMBOL, 80)
        header_view.resizeSection(COL_LINE, LINE_WIDTH)
        header_view.resizeSection(COL_FABRIC, 110)
        header_view.resizeSection(COL_SPLIT, SPLIT_WIDTH)
        header_view.resizeSection(COL_POINTS, 130)
        header_view.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        header_view.setHighlightSections(False)
        points_header = self.table.horizontalHeaderItem(COL_POINTS)
        if points_header is not None:
            points_header.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.table.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        self.table.setItemDelegate(_RowBackground(self.table))
        self.table.setItemDelegateForColumn(COL_LINE, LineDelegate(self.table))
        self.table.setShowGrid(False)
        # Tab only: a click keeps the look and behaviour it had.
        self.table.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.table.setTabKeyNavigation(False)
        self.table.installEventFilter(self)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.preview = ColorGridPreview()
        preview_side = QWidget()
        preview_column = QVBoxLayout(preview_side)
        preview_column.setContentsMargins(12, 0, 0, 0)
        preview_column.addWidget(make_label("Prévia com estas cores", "summary"))
        self.all_colors_button = make_button("Mostrar todas as cores")
        self.all_colors_button.setEnabled(False)
        self.all_colors_button.clicked.connect(self.show_all_colors)
        preview_column.addWidget(
            self.all_colors_button, alignment=Qt.AlignmentFlag.AlignLeft
        )
        hint = make_label(
            "Cada quadrado tem a cor da lista. Clique em uma cor da lista "
            "para destacá-la aqui.",
            "hint",
        )
        hint.setWordWrap(True)
        preview_column.addWidget(hint)
        preview_column.addWidget(self.preview, 1)
        zoom_row = QHBoxLayout()
        self.preview_zoom = ZoomButtons(self.preview)
        zoom_row.addWidget(self.preview_zoom)
        zoom_row.addStretch(1)
        preview_column.addLayout(zoom_row)
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(preview_side)
        self.splitter.setStretchFactor(0, 5)
        self.splitter.setStretchFactor(1, 2)
        # The table needs most of the width; the preview takes the rest and
        # can be widened by dragging the divider.
        self.splitter.setSizes([5000, 2000])
        preview_side.setMinimumWidth(PREVIEW_MIN_PX)
        layout.addWidget(self.splitter, 1)

        self._preview_side = preview_side
        self._list: ColorList | None = None
        self._clicked_row: int | None = None
        self._showing_all = False
        self.picker: SymbolPicker | None = None
        self.table.cellClicked.connect(self._cell_clicked)
        self.toast = Toast(self)
        self.toast.undo_requested.connect(self.undo_requested)
        self.merge_button.clicked.connect(self._merge)
        self.slider.valueChanged.connect(self._value_changed)
        self.slider.sliderReleased.connect(self._released)

    @property
    def sensitivity(self) -> int:
        """Level shown on the slider."""
        return self.slider.value()

    def show_colors(
        self, colors: ColorList, sensitivity: Sensitivity, exact: bool = False
    ) -> None:
        """Show the colors and the sensitivity used to find them.

        Args:
            colors: The colors, in the order to show them.
            sensitivity: The sensitivity they were found with.
            exact: True when the colors were read from a vector file. The
                sensitivity changes nothing then, so a note takes the place
                of the slider (RF16).
        """
        self._list = colors
        self._clicked_row = None
        self._showing_all = False
        self.preview.highlight(frozenset())
        self.all_colors_button.setEnabled(False)
        self._show_exact(exact)
        self.slider.blockSignals(True)
        self.slider.setValue(sensitivity.level)
        self.slider.blockSignals(False)
        self._enable_steps()
        groups = colors.groups
        self.table.setRowCount(0)  # drop the widgets of the old rows
        self.table.setRowCount(len(groups))
        for row, group in enumerate(groups):
            hex_code = "#{:02X}{:02X}{:02X}".format(*group.rgb)
            select = QCheckBox()
            select.setAccessibleName(f"Selecionar {group.name} para juntar")
            select.toggled.connect(self._ticked)
            select.toggled.connect(self._selection_changed)
            self.table.setCellWidget(row, COL_SELECT, _centered(select))
            color_item = QTableWidgetItem(swatch_icon(group.rgb), "")
            color_item.setToolTip(hex_code)
            color_item.setData(Qt.ItemDataRole.AccessibleTextRole, f"Cor {hex_code}")
            self.table.setItem(row, COL_COLOR, color_item)
            symbol_item = QTableWidgetItem(group.symbol)
            symbol_item.setFont(SYMBOL_FONT)
            symbol_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            symbol_item.setData(
                Qt.ItemDataRole.AccessibleTextRole,
                f"Símbolo {group.symbol}. Clique para trocar",
            )
            symbol_item.setToolTip("Clique para trocar o símbolo")
            self.table.setItem(row, COL_SYMBOL, symbol_item)
            name = QLineEdit(group.name)
            name.setObjectName("colorName")
            name.setAccessibleName(f"Nome da cor {group.name}")
            name.editingFinished.connect(self._renamed)
            name.installEventFilter(self)
            self.table.setCellWidget(row, COL_NAME, name)
            self.table.setItem(row, COL_LINE, QTableWidgetItem())
            self._show_line(row, group)
            fabric = QCheckBox("Tecido")
            fabric.setChecked(group.fabric)
            fabric.setAccessibleName(f"Marcar {group.name} como tecido")
            fabric.setToolTip("Tecido não é bordado e não entra nos pontos a bordar.")
            fabric.toggled.connect(self._fabric_toggled)
            self.table.setCellWidget(row, COL_FABRIC, _centered(fabric))
            if group.merged:
                split = make_button("Separar")
                split.setAccessibleName(f"Separar {group.name} nas cores originais")
                split.clicked.connect(self._split)
                self.table.setCellWidget(row, COL_SPLIT, _centered(split))
                # The padding of the cell would otherwise cut the button.
                split.ensurePolished()
                self.table.setColumnWidth(
                    COL_SPLIT,
                    max(SPLIT_WIDTH, split.sizeHint().width() + 2 * CELL_PADDING),
                )
            count_item = QTableWidgetItem(points_text(group.count, group.half_count))
            count_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, COL_POINTS, count_item)
        self._refresh()
        self._show_legend_gaps(colors)
        self.preview.show_colors(colors.chart_colors)

    def keep_colors(self, colors: ColorList) -> None:
        """Take a list with the same colors, without redrawing the rows.

        Args:
            colors: The list with new names, symbols, fabric marks or threads.
        """
        self._list = colors
        for row, group in enumerate(colors.groups):
            item = self.table.item(row, COL_SYMBOL)
            if item is not None:
                item.setText(group.symbol)
            self._show_line(row, group)
            name = self.table.cellWidget(row, COL_NAME)
            if isinstance(name, QLineEdit) and name.text() != group.name:
                name.setText(group.name)
        self._refresh()

    def _show_line(self, row: int, group: ColorGroup) -> None:
        """Write the thread of a color in its row."""
        item = self.table.item(row, COL_LINE)
        if item is None:
            return
        line = f"{group.brand} {group.code}" if group.code else NO_LINE
        notes = [SUGGESTION] if group.suggested else []
        if group.legend_code:
            notes.append(f"legenda: {group.legend_brand} {group.legend_code}")
        elif group.code and (name := self._equivalent(group.brand, group.code)):
            notes.append(f"equivalente sugerido: {name}")
        note = "\n".join(notes)
        item.setText(line)
        item.setData(NOTE_ROLE, note)
        self.table.setRowHeight(row, NOTED_ROW_PX if len(notes) > 1 else ROW_PX)
        spoken = f"Linha {line}" if group.code else "Linha não informada"
        if note:
            spoken = f"{spoken}, {', '.join(notes)}"
        item.setData(Qt.ItemDataRole.AccessibleTextRole, spoken)
        item.setToolTip("Clique para trocar a linha")

    def set_equivalents(self, equivalent: Callable[[str, str], str]) -> None:
        """Set how to find the equivalent suggested for a thread (RF40).

        Args:
            equivalent: Gives a name such as "DMC 666" for a brand and code,
                or an empty text.
                It takes effect on the colors shown next.
        """
        self._equivalent = equivalent

    def show_notice(self, text: str) -> None:
        """Tell the person what a merge or split did, with "Desfazer".

        Args:
            text: The message.
        """
        self.toast.show_message(text)

    def selected_rows(self) -> list[int]:
        """Positions of the colors the person ticked, from the top."""
        return [
            row
            for row in range(self.table.rowCount())
            if self._select_box(row).isChecked()
        ]

    def clear(self) -> None:
        """Show no colors, back at the default sensitivity."""
        self.slider.blockSignals(True)
        self.slider.setValue(DEFAULT_SENSITIVITY)
        self.slider.blockSignals(False)
        self._enable_steps()
        self._show_exact(False)
        self.table.setRowCount(0)
        self.preview.show_colors(None)
        self.summary.setText("")
        self.doubt_notice.hide()
        self.legend_notice.hide()
        self._legend_dismissed = ""
        self._similar_kept = set()
        self.similar_notice.hide()
        self._list = None
        self._clicked_row = None
        self._showing_all = False
        self.preview.highlight(frozenset())
        self.all_colors_button.setEnabled(False)
        self.toast.hide()
        self._selection_changed()

    def _show_exact(self, exact: bool) -> None:
        self.sensitivity_controls.setVisible(not exact)
        self.exact_note.setVisible(exact)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        """Stack the parts in a small window; keep the notice at the bottom."""
        super().resizeEvent(event)
        self._arrange(self.width() < NARROW_PAGE)
        self.toast.reposition()

    def _arrange(self, narrow: bool) -> None:
        """Put the preview under the list, and the controls one below another."""
        direction = Qt.Orientation.Vertical if narrow else Qt.Orientation.Horizontal
        if direction == self.splitter.orientation():
            return
        self.splitter.setOrientation(direction)
        self.table.setMinimumHeight(4 * ROW_PX if narrow else 0)
        self._preview_side.setMinimumHeight(260 if narrow else 0)
        self._preview_side.setMinimumWidth(0 if narrow else PREVIEW_MIN_PX)
        self.merge_hint.setWordWrap(narrow)
        self._controls.setDirection(
            QBoxLayout.Direction.TopToBottom
            if narrow
            else QBoxLayout.Direction.LeftToRight
        )
        self.splitter.setSizes([5000, 3000] if narrow else [5000, 2000])

    def _refresh(self) -> None:
        """Update the summary and how each row looks from the list."""
        colors = self._list
        if colors is None:
            return
        for row, group in enumerate(colors.groups):
            select = self._select_box(row)
            if group.fabric:
                select.setChecked(False)
            select.setEnabled(not group.fabric)
            muted = QColor(MUTED if group.fabric else TEXT)
            item = self.table.item(row, COL_POINTS)
            if item is not None:
                item.setForeground(muted)
            name = self.table.cellWidget(row, COL_NAME)
            if isinstance(name, QLineEdit):
                name.setStyleSheet(f"color: {muted.name()};" if group.fabric else "")
            fabric = self._fabric_box(row)
            fabric.blockSignals(True)
            fabric.setChecked(group.fabric)
            fabric.blockSignals(False)
        if any(group.fabric for group in colors.groups):
            stitch = colors.stitch_groups
            self.summary.setText(
                f"{plural(len(stitch), 'cor', 'cores')} · "
                f"{points_text(colors.stitch_count, colors.half_stitch_count)} "
                "a bordar"
            )
        else:
            total = sum(group.count for group in colors.groups)
            halves = sum(group.half_count for group in colors.groups)
            self.summary.setText(
                f"{plural(len(colors.groups), 'cor', 'cores')} · "
                f"{points_text(total, halves)}"
            )
        self._show_doubts(colors)
        self._show_similar(colors)
        self._selection_changed()

    def _show_similar(self, colors: ColorList) -> None:
        """Suggest joining the most alike pair the person did not keep apart."""
        self._similar_rows = None
        for pair in colors.similar_pairs():
            first, second = colors.groups[pair.first], colors.groups[pair.second]
            if _pair_key(first, second) in self._similar_kept:
                continue
            self._similar_rows = (pair.first, pair.second)
            self.similar_text.setText(
                f"“{first.name}” e “{second.name}” são muito parecidas. "
                "Talvez sejam a mesma linha."
            )
            break
        self.similar_notice.setVisible(self._similar_rows is not None)

    def _merge_similar(self) -> None:
        if self._similar_rows is not None:
            self.merge_requested.emit(list(self._similar_rows))

    def _keep_similar(self) -> None:
        colors, rows = self._list, self._similar_rows
        if colors is None or rows is None:
            return
        self._similar_kept.add(
            _pair_key(colors.groups[rows[0]], colors.groups[rows[1]])
        )
        self._show_similar(colors)

    def _show_legend_gaps(self, colors: ColorList) -> None:
        """Warn about the colors whose count differs from the legend (RF14)."""
        lines = []
        for gap in colors.count_differences:
            line = f"{gap.brand} {gap.code}" if gap.code else gap.name
            lines.append(
                f"{line}: a legenda diz {plural(gap.legend, 'ponto', 'pontos')} "
                f"e o app achou {gap.found}."
            )
        text = "\n".join(lines)
        if lines:
            text = "A contagem da legenda não bate com a do app.\n" + text
        self.legend_text.setText(text)
        self.legend_notice.setVisible(bool(text) and text != self._legend_dismissed)

    def _legend_understood(self) -> None:
        self._legend_dismissed = self.legend_text.text()
        self.legend_notice.hide()

    def _show_doubts(self, colors: ColorList) -> None:
        cells = colors.doubtful_cells
        self.doubt_notice.setVisible(bool(cells))
        done = all(cell.checked for cell in cells)
        self.doubt_icon.setText("✓" if done else "ⓘ")
        if self.doubt_notice.property("done") != done:
            # The style sheet turns the notice green; Qt must read it again.
            self.doubt_notice.setProperty("done", done)
            for widget in (self.doubt_notice, self.doubt_icon, self.review_button):
                widget.style().unpolish(widget)
                widget.style().polish(widget)
        if done:
            self.doubt_text.setText(
                "Você conferiu todos os pontos em que o app teve pouca certeza."
            )
        else:
            self.doubt_text.setText(
                f"O app teve pouca certeza em {plural(len(cells), 'ponto', 'pontos')}."
            )

    def open_symbol_picker(self, row: int) -> SymbolPicker | None:
        """Open the panel to pick another symbol for a color.

        Args:
            row: Position of the color in the list.

        Returns:
            The panel, or None if there is no such color.
        """
        colors = self._list
        if colors is None or not 0 <= row < len(colors.groups):
            return None
        if self.picker is not None:
            self.picker.close()
        picker = SymbolPicker(
            colors.groups[row].symbol, colors.symbols_in_use(row), self
        )
        picker.chosen.connect(lambda symbol: self.symbol_requested.emit(row, symbol))
        self.picker = picker
        item = self.table.item(row, COL_SYMBOL)
        if item is not None:
            cell = self.table.visualItemRect(item)
            picker.popup_at(self.table.viewport().mapToGlobal(cell.bottomLeft()))
        return picker

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Highlight a color of a name field; give the list its keys.

        Args:
            watched: A name field or the list of colors.
            event: The event.

        Returns:
            True for a key that clicked a cell of the list; otherwise False,
            so the widget handles the event as usual.
        """
        if watched is self.table:
            return self._table_event(event)
        if event.type() == QEvent.Type.FocusIn and isinstance(watched, QWidget):
            row = self._row_of(watched)
            if row >= 0:
                self._clicked_row = row
                self._showing_all = False
                self._highlight()
        return False

    def _table_event(self, event: QEvent) -> bool:
        """Enter or Space on the current cell do what a click does (RNF10)."""
        if (
            event.type() == QEvent.Type.FocusIn
            and not self.table.currentIndex().isValid()
        ):
            self.table.setCurrentCell(0, COL_SYMBOL)
        if event.type() == QEvent.Type.KeyPress and isinstance(event, QKeyEvent):
            keys = (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space)
            index = self.table.currentIndex()
            if event.key() in keys and index.isValid():
                self._cell_clicked(index.row(), index.column())
                return True
        return False

    def _cell_clicked(self, row: int, col: int) -> None:
        self._showing_all = False
        if col == COL_SYMBOL:
            self._clicked_row = row
            self._highlight()
            self.open_symbol_picker(row)
            return
        if col == COL_LINE:
            self._clicked_row = row
            self._highlight()
            self.line_requested.emit(row)
            return
        # A second click on the same color shows all of them again.
        self._clicked_row = None if row == self._clicked_row else row
        self._highlight()

    def show_all_colors(self) -> None:
        """Stop highlighting, keeping the colors ticked to be joined."""
        self._clicked_row = None
        self._showing_all = True
        self._highlight()

    def _ticked(self) -> None:
        self._showing_all = False

    def _highlight(self) -> None:
        """Make the clicked and the ticked colors stand out."""
        rows: set[int] = set()
        if not self._showing_all:
            rows.update(self.selected_rows())
            if self._clicked_row is not None:
                rows.add(self._clicked_row)
        self.preview.highlight(frozenset(rows))
        self.all_colors_button.setEnabled(bool(rows))
        for row in range(self.table.rowCount()):
            brush = HIGHLIGHT_ROW if row in rows else QColor(0, 0, 0, 0)
            for col in range(self.table.columnCount()):
                item = self.table.item(row, col)
                if item is None:
                    item = QTableWidgetItem()
                    self.table.setItem(row, col, item)
                item.setBackground(brush)

    def _fabric_box(self, row: int) -> QCheckBox:
        holder = self.table.cellWidget(row, COL_FABRIC)
        box = holder.findChild(QCheckBox) if holder is not None else None
        assert box is not None
        return box

    def _fabric_toggled(self, checked: bool) -> None:
        sender = self.sender()
        row = -1
        for candidate in range(self.table.rowCount()):
            if self._fabric_box(candidate) is sender:
                row = candidate
        if row >= 0:
            self.fabric_requested.emit(row, checked)

    def _select_box(self, row: int) -> QCheckBox:
        holder = self.table.cellWidget(row, COL_SELECT)
        box = holder.findChild(QCheckBox) if holder is not None else None
        assert box is not None
        return box

    def _row_of(self, widget: QWidget | None) -> int:
        # Rows are rebuilt on every change, so find the row from the widget.
        while widget is not None:
            for row in range(self.table.rowCount()):
                for col in (COL_SELECT, COL_NAME, COL_SPLIT):
                    if self.table.cellWidget(row, col) is widget:
                        return row
            widget = widget.parentWidget()
        return -1

    def _selection_changed(self) -> None:
        chosen = self.selected_rows()
        if self._list is not None:
            self._highlight()
        count = len(chosen)
        self.merge_button.setEnabled(count >= 2)
        if count >= 2 and self._list is not None:
            first = self._list.groups[chosen[0]].name
            self.merge_button.setText(f"Juntar {count} cores")
            self.merge_hint.setText(
                f"Os pontos vão para “{first}”, a primeira da lista. "
                "Dá para separar depois."
            )
        else:
            self.merge_button.setText("Juntar cores")
            self.merge_hint.setText(MERGE_HINT)

    def _merge(self) -> None:
        chosen = self.selected_rows()
        if len(chosen) >= 2:
            self.merge_requested.emit(chosen)

    def _split(self) -> None:
        sender = self.sender()
        row = self._row_of(sender if isinstance(sender, QWidget) else None)
        if row >= 0:
            self.split_requested.emit(row)

    def _renamed(self) -> None:
        sender = self.sender()
        row = self._row_of(sender if isinstance(sender, QWidget) else None)
        if row < 0 or self._list is None:
            return
        edit = self.table.cellWidget(row, COL_NAME)
        assert isinstance(edit, QLineEdit)
        current = self._list.groups[row].name
        typed = edit.text().strip()
        if not typed:
            edit.setText(current)
        elif typed != current:
            self.rename_requested.emit(row, typed)

    def _step_sensitivity(self, step: int) -> None:
        self.slider.setValue(self.slider.value() + step)

    def _enable_steps(self) -> None:
        """Turn off the button of the end the slider is already at."""
        self.fewer_button.setEnabled(self.slider.value() > self.slider.minimum())
        self.more_button.setEnabled(self.slider.value() < self.slider.maximum())

    def _value_changed(self, level: int) -> None:
        self._enable_steps()
        # Dragging waits for the release; keys and clicks on the track do not.
        if not self.slider.isSliderDown():
            self.sensitivity_changed.emit(level)

    def _released(self) -> None:
        self.sensitivity_changed.emit(self.slider.value())
