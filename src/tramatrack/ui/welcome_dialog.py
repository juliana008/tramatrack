"""The explanation shown the first time the app is opened."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from tramatrack.ui.cards import add_text, make_card, make_scroll
from tramatrack.ui.focus_ring import RING_ONLY_WHEN_SCROLLABLE
from tramatrack.ui.style import TEXT
from tramatrack.ui.widgets import make_button, make_label

STEPS = (
    "1. Clique em Importar gráfico e escolha o arquivo do seu computador.",
    "2. Confira o grid: os quatro cantos e a quantidade de quadrados.",
    "3. Confira as cores, junte as repetidas e marque qual é o tecido.",
    "4. Dê um nome, escolha a pasta e comece a bordar.",
)

FILE_TYPES = "PNG, JPG (ou JPEG) e PDF, com uma ou várias páginas."

GOOD_IMAGE = (
    "Uma imagem do gráfico em quadradinhos, como o desenho abaixo: cada "
    "quadrado é um ponto, com uma cor ou um símbolo. De preferência reta, "
    "nítida e com o grid inteiro aparecendo."
)

BAD_IMAGE = "Foto de um bordado pronto ou desenho sem quadradinhos não serve."

_DESIGN = (
    "....................",
    ".......rr..rr.......",
    "......rrrrrrrr......",
    "......rrrrrrrr......",
    "......rrrrrrrr......",
    ".......rrrrrr.......",
    "........rrrr........",
    ".........gg.........",
    "....gg...gg...gg....",
    ".....gg..gg..gg.....",
    "......gg.gg.gg......",
    ".......gggggg.......",
    "........gggg........",
    "....................",
)
_COLORS = {"r": "#C4573F", "g": "#5E8259"}
_CELL = 16


def example_grid(ratio: int = 2) -> QPixmap:
    """Draw a small chart of a flower, with its grid and symbols.

    Args:
        ratio: Device pixels per logical pixel.

    Returns:
        The drawing.
    """
    rows, cols = len(_DESIGN), len(_DESIGN[0])
    width, height = cols * _CELL + 2, rows * _CELL + 2
    pixmap = QPixmap(width * ratio, height * ratio)
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(pixmap)
    font = QFont()
    font.setPixelSize(11)
    painter.setFont(font)
    for row, line in enumerate(_DESIGN):
        for col, key in enumerate(line):
            if key not in _COLORS:
                continue
            cell = QRectF(1 + col * _CELL, 1 + row * _CELL, _CELL, _CELL)
            painter.fillRect(cell, QColor(_COLORS[key]))
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(
                cell, Qt.AlignmentFlag.AlignCenter, "×" if key == "r" else "•"
            )
    for index in range(cols + 1):
        painter.setPen(QPen(QColor(TEXT), 2 if index % 10 == 0 else 0.5))
        x = 1 + index * _CELL
        painter.drawLine(x, 1, x, height - 1)
    for index in range(rows + 1):
        painter.setPen(QPen(QColor(TEXT), 2 if index % 10 == 0 else 0.5))
        y = 1 + index * _CELL
        painter.drawLine(1, y, width - 1, y)
    painter.end()
    return pixmap


class WelcomeDialog(QDialog):
    """How to import a chart, which files and which images work.

    It is accepted when the person asks to import right away.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the dialog.

        Args:
            parent: Window the dialog belongs to.
        """
        super().__init__(parent)
        self.setWindowTitle("Boas-vindas")
        self.resize(880, 600)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 16)

        content = QWidget()
        body = QVBoxLayout(content)
        body.setContentsMargins(8, 8, 12, 8)
        body.setSpacing(14)
        body.addWidget(make_label("Boas-vindas ao TramaTrack", "panel-heading"))
        columns = QHBoxLayout()
        columns.setSpacing(14)
        left = QVBoxLayout()
        left.setSpacing(14)
        columns.addLayout(left, 1)
        body.addLayout(columns)
        card, steps = make_card("Como importar um projeto")
        for text in STEPS:
            add_text(steps, text)
        left.addWidget(card)
        card, files = make_card("Arquivos aceitos")
        add_text(files, FILE_TYPES)
        left.addWidget(card)
        left.addStretch(1)
        card, image = make_card("Qual imagem serve")
        add_text(image, GOOD_IMAGE)
        self.example = QLabel()
        self.example.setPixmap(example_grid())
        self.example.setAccessibleName("Exemplo de gráfico com o desenho de uma flor")
        image.addWidget(self.example, alignment=Qt.AlignmentFlag.AlignHCenter)
        add_text(image, BAD_IMAGE, "muted")
        image.addStretch(1)
        columns.addWidget(card, 1)
        body.addStretch(1)
        scroll = make_scroll(content)
        scroll.setProperty(RING_ONLY_WHEN_SCROLLABLE, True)
        layout.addWidget(scroll, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.later_button = make_button("Agora não")
        self.later_button.clicked.connect(self.reject)
        self.import_button = make_button("Importar gráfico", "primary")
        self.import_button.clicked.connect(self.accept)
        self.import_button.setDefault(True)
        buttons.addWidget(self.later_button)
        buttons.addWidget(self.import_button)
        layout.addLayout(buttons)
        # Without this the list of texts would be the first to get the focus.
        self.import_button.setFocus()
