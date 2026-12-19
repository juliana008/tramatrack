"""Cores step of the import: the colors found and their sensitivity (RF10)."""

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.colors import (
    DEFAULT_SENSITIVITY,
    MAX_SENSITIVITY,
    MIN_SENSITIVITY,
    ChartColors,
    Rgb,
    Sensitivity,
)
from tramatrack.ui.widgets import make_label

SWATCH_PX = 32
ROW_PX = 54
SWATCH_BORDER = QColor(46, 42, 38, 51)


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


class ColorStep(QWidget):
    """The colors found on the chart, with the slider to find more or fewer."""

    sensitivity_changed = Signal(int)
    """Emitted with the new sensitivity level once the person lets go."""

    def __init__(self) -> None:
        """Build the heading, the sensitivity slider and the color list."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.addWidget(make_label("Confira as cores encontradas", "heading"))
        header.addStretch(1)
        self.summary = make_label("", "summary")
        header.addWidget(self.summary)
        layout.addLayout(header)

        controls = QHBoxLayout()
        controls.addStretch(1)
        controls.addWidget(make_label("Sensibilidade", "summary"))
        controls.addSpacing(8)
        controls.addWidget(make_label("Menos cores", "hint"))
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
        controls.addWidget(self.slider)
        controls.addWidget(make_label("Mais cores", "hint"))
        layout.addLayout(controls)

        self.table = QTableWidget(0, 2)
        self.table.setObjectName("colorTable")
        self.table.setHorizontalHeaderLabels(["COR", "PONTOS"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ROW_PX)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header_view.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header_view.resizeSection(1, 200)
        header_view.setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
        header_view.setHighlightSections(False)
        points_header = self.table.horizontalHeaderItem(1)
        if points_header is not None:
            points_header.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
        self.table.setIconSize(QSize(SWATCH_PX, SWATCH_PX))
        self.table.setShowGrid(False)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(self.table, 1)

        self.slider.valueChanged.connect(self._value_changed)
        self.slider.sliderReleased.connect(self._released)

    @property
    def sensitivity(self) -> int:
        """Level shown on the slider."""
        return self.slider.value()

    def show_colors(self, colors: ChartColors, sensitivity: Sensitivity) -> None:
        """Show the colors found and the sensitivity used to find them.

        Args:
            colors: The colors, in the order to show them.
            sensitivity: The sensitivity they were found with.
        """
        self.slider.blockSignals(True)
        self.slider.setValue(sensitivity.level)
        self.slider.blockSignals(False)
        counts = colors.counts
        self.table.setRowCount(len(colors.palette))
        for row, (rgb, count) in enumerate(zip(colors.palette, counts, strict=True)):
            hex_code = "#{:02X}{:02X}{:02X}".format(*rgb)
            color_item = QTableWidgetItem(swatch_icon(rgb), "")
            color_item.setToolTip(hex_code)
            color_item.setData(Qt.ItemDataRole.AccessibleTextRole, f"Cor {hex_code}")
            count_item = QTableWidgetItem(plural(count, "ponto", "pontos"))
            count_item.setTextAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            self.table.setItem(row, 0, color_item)
            self.table.setItem(row, 1, count_item)
        self.summary.setText(
            f"{plural(len(colors.palette), 'cor', 'cores')} · "
            f"{plural(sum(counts), 'ponto', 'pontos')}"
        )

    def clear(self) -> None:
        """Show no colors, back at the default sensitivity."""
        self.slider.blockSignals(True)
        self.slider.setValue(DEFAULT_SENSITIVITY)
        self.slider.blockSignals(False)
        self.table.setRowCount(0)
        self.summary.setText("")

    def _value_changed(self, level: int) -> None:
        # Dragging waits for the release; keys and clicks on the track do not.
        if not self.slider.isSliderDown():
            self.sensitivity_changed.emit(level)

    def _released(self) -> None:
        self.sensitivity_changed.emit(self.slider.value())
