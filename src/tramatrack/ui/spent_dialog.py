"""Window with the skeins spent on a project (RF56)."""

import sqlite3
from collections.abc import Callable, Mapping
from functools import partial

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tramatrack.application.spent_skeins import SpentColor, SpentSheet
from tramatrack.domain.stash import MAX_SKEINS, Stock
from tramatrack.domain.threads import Thread
from tramatrack.ui.color_step import SWATCH_PX, swatch_icon
from tramatrack.ui.left_out_notice import LeftOutNotice
from tramatrack.ui.threads_page import stock_text
from tramatrack.ui.widgets import make_button, make_label

SIZE = QSize(520, 600)
TITLE = "Meadas gastas"
WHILE_STITCHING = (
    "Clique em + quando uma meada acabar. Ela sai do seu estoque na hora; "
    "o − desfaz e a devolve."
)
WHEN_FINISHED = (
    "Quantas meadas você gastou de cada cor? Os números já vêm preenchidos: "
    "ajuste o que precisar."
)
TAKE_TEXT = "Tirar do meu estoque"
ALREADY_TAKEN = "As que você registrou bordando não saem de novo."
NO_COLORS = (
    "Nenhuma cor deste projeto tem linha do catálogo Anchor. Importe o catálogo "
    "em “Linhas” ou escolha a linha no cartão de cada cor."
)
NOT_SAVED = "Não foi possível salvar as meadas."

Add = Callable[[Thread, int], tuple[int, Stock]]
"""Records skeins of a thread, or undoes them; gives the total and the stock."""

Inform = Callable[[Mapping[Thread, int], bool], None]
"""Saves the skeins spent of each thread, taking them from the stash or not."""


class SpentDialog(QDialog):
    """One row for each color, with "−" and "+".

    While the project is being stitched each click is saved at once. For a
    finished project the numbers are saved together, with "Salvar".
    """

    def __init__(
        self,
        sheet: SpentSheet,
        add: Add,
        inform: Inform,
        parent: QWidget | None = None,
    ) -> None:
        """Build the window.

        Args:
            sheet: The project and its colors.
            add: Records one skein while stitching; raises sqlite3.Error when
                it cannot.
            inform: Saves a finished project; raises sqlite3.Error when it
                cannot.
            parent: Widget the window belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle(TITLE)
        self.setModal(True)
        self.resize(SIZE)
        self._add = add
        self._inform = inform
        self._finished = sheet.completed
        self._colors = sheet.colors
        self._values = [color.value for color in sheet.colors]
        self.minus_buttons: list[QPushButton] = []
        self.plus_buttons: list[QPushButton] = []
        self.count_labels: list[QLabel] = []
        self.detail_labels: list[QLabel] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(make_label(TITLE, "heading"))
        name = make_label(sheet.project.name, "summary")
        name.setTextFormat(Qt.TextFormat.PlainText)
        name.setWordWrap(True)
        layout.addWidget(name)
        hint = make_label(WHEN_FINISHED if self._finished else WHILE_STITCHING, "muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        if sheet.colors:
            layout.addWidget(self._build_list(), 1)
        else:
            empty = make_label(NO_COLORS, "muted")
            empty.setWordWrap(True)
            layout.addWidget(empty)
            layout.addStretch(1)

        self.left_out = LeftOutNotice()
        self.left_out.show_text(_left_out_text(sheet) if sheet.colors else "")
        layout.addWidget(self.left_out)

        editing = self._finished and bool(sheet.colors)
        self.take_box = QCheckBox(TAKE_TEXT)
        self.take_box.setChecked(True)
        self.take_box.setVisible(editing)
        layout.addWidget(self.take_box)
        self.taken_label = make_label(ALREADY_TAKEN, "muted")
        self.taken_label.setWordWrap(True)
        self.taken_label.setVisible(editing and sheet.recorded)
        layout.addWidget(self.taken_label)

        self.status = make_label("", "error")
        self.status.setWordWrap(True)
        self.status.setVisible(False)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        later = "Cancelar" if sheet.informed else "Agora não"
        self.close_button = make_button(later if editing else "Fechar")
        self.close_button.clicked.connect(self.reject)
        buttons.addWidget(self.close_button)
        self.save_button = make_button("Salvar", "primary")
        self.save_button.clicked.connect(self._save)
        self.save_button.setVisible(editing)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)
        # Enter must not save or close by accident.
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False)

    def _build_list(self) -> QScrollArea:
        host = QWidget()
        rows = QVBoxLayout(host)
        rows.setContentsMargins(6, 6, 12, 6)
        rows.setSpacing(10)
        for row, color in enumerate(self._colors):
            rows.addLayout(self._build_row(row, color))
        rows.addStretch(1)
        scroller = QScrollArea()
        scroller.setObjectName("pageScroll")
        scroller.setWidgetResizable(True)
        scroller.setFrameShape(QFrame.Shape.NoFrame)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroller.setWidget(host)
        # Tab goes to the buttons, and the list scrolls to the one reached.
        scroller.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return scroller

    def _build_row(self, row: int, color: SpentColor) -> QHBoxLayout:
        thread = color.thread
        line = QHBoxLayout()
        line.setSpacing(8)
        swatch = QLabel()
        swatch.setPixmap(swatch_icon(thread.rgb).pixmap(SWATCH_PX, SWATCH_PX))
        line.addWidget(swatch)
        texts = QVBoxLayout()
        texts.setSpacing(0)
        texts.addWidget(make_label(thread.name, "summary"))
        detail = make_label(_detail(color.estimate, color.stock), "muted")
        self.detail_labels.append(detail)
        texts.addWidget(detail)
        line.addLayout(texts, 1)
        count = make_label(str(self._values[row]), "summary")
        count.setMinimumWidth(44)
        count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_labels.append(count)
        for text, delta, verb, buttons in (
            ("−", -1, "Tirar", self.minus_buttons),
            ("+", 1, "Somar", self.plus_buttons),
        ):
            button = make_button(text, "step")
            button.setAccessibleName(f"{verb} uma meada gasta de {thread.name}")
            button.clicked.connect(partial(self._change, row, delta))
            button.setEnabled(delta > 0 or self._values[row] > 0)
            buttons.append(button)
            line.addWidget(button)
            if delta < 0:
                line.addWidget(count)
        return line

    def _change(self, row: int, delta: int, _checked: bool = False) -> None:
        value = min(max(self._values[row] + delta, 0), MAX_SKEINS)
        if value == self._values[row]:
            return
        color = self._colors[row]
        if not self._finished:
            try:
                value, stock = self._add(color.thread, delta)
            except sqlite3.Error:
                self._show_error()
                return
            self.status.setVisible(False)
            self.detail_labels[row].setText(_detail(color.estimate, stock))
        self._values[row] = value
        self.count_labels[row].setText(str(value))
        self.minus_buttons[row].setEnabled(value > 0)

    def _save(self) -> None:
        counts = {
            color.thread: value
            for color, value in zip(self._colors, self._values, strict=True)
        }
        try:
            self._inform(counts, self.take_box.isChecked())
        except sqlite3.Error:
            self._show_error()
            return
        self.accept()

    def _show_error(self) -> None:
        self.status.setText(NOT_SAVED)
        self.status.setVisible(True)


def _detail(estimate: int, stock: Stock) -> str:
    return f"Estimativa: {estimate} · Em casa: {stock_text(stock)}"


def _left_out_text(sheet: SpentSheet) -> str:
    if not sheet.left_out:
        return ""
    names = ", ".join(sheet.left_out)
    return f"Sem linha Anchor, não aparecem aqui: {names}"
