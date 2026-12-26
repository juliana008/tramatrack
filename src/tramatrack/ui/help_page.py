"""The "Ajuda" screen: shortcuts, how to mark areas and first steps."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import QBoxLayout, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from tramatrack import __version__
from tramatrack.ui.cards import add_text, make_card, make_scroll
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.widgets import make_button, make_label

SHORTCUTS = (
    ("Marcar ou desmarcar um ponto", "Clique ou Espaço"),
    ("Escolher o ponto pelo teclado", "Tab até o gráfico, depois setas"),
    ("Marcar vários pontos seguidos", "Arrastar"),
    ("Marcar uma área", "Shift + arrastar"),
    ("Desmarcar uma área", "Ctrl + Shift + arrastar"),
    ("Zoom", "Rodinha do mouse, + ou −"),
    ("Mover o gráfico", "Arrastar com o botão direito, ou setas"),
    ("Próximo ponto que falta", "P"),
    ("Ver o gráfico inteiro", "0"),
    ("Cancelar a área; fora disso, todas as cores", "Esc"),
    ("Desfazer / refazer", "Ctrl + Z / Ctrl + Y"),
    ("Andar entre botões e campos", "Tab / Shift + Tab"),
)

AREA_TEXTS = (
    "Segure Shift e arraste: o retângulo azul mostra “Marcar N pontos”. Com "
    "Ctrl + Shift, a borda fica tracejada e mostra “Desmarcar N pontos”.",
    "Com uma cor escolhida, só os pontos dela mudam, também no clique, no "
    "arraste e no teclado. Sem cor escolhida, mudam todas as cores. O tecido "
    "nunca é marcado. Errou? Ctrl + Z desfaz.",
)

FIRST_STEPS = (
    "Em Projetos, clique em Importar gráfico.",
    "Confira o grid: os cantos e a quantidade de quadrados.",
    "Confira as cores e os pontos a conferir, junte as repetidas e marque o tecido.",
    "Dê um nome, escolha a pasta e pronto para bordar.",
)

THREADS_TEXTS = (
    "Em Linhas, importe o PDF do catálogo Anchor ou DMC e marque com + e − as "
    "meadas que você tem.",
    "“Falta comprar” compara o seu estoque com o que os projetos abertos pedem, e "
    "“Lista de compras” junta o que falta.",
    "Na tela de bordar, “Meadas” registra as meadas que você gastou.",
)

BACKUP_TEXTS = (
    "Em Configurações, “Exportar tudo” salva os projetos e as meadas em um arquivo "
    ".zip. “Importar backup” traz tudo de volta, sem apagar o que já existe.",
    "O catálogo de linhas não vai no backup: em outro computador, importe o PDF "
    "de novo.",
)

ABOUT = (
    f"TramaTrack {__version__} · criado por Juliana (juliana008) · "
    "licença AGPL-3.0-or-later\nSeus gráficos ficam só neste computador."
)


class HelpPage(QWidget):
    """Cards of help, two columns or one in a small window."""

    welcome_requested = Signal()
    """Emitted when the person asks to see the first explanation again."""

    def __init__(self) -> None:
        """Build the page."""
        super().__init__()
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        content = QWidget()
        layout = self._layout = QVBoxLayout(content)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(22)
        self.heading = make_label("Ajuda", "heading")
        layout.addWidget(self.heading)

        self._columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._columns.setSpacing(20)
        left = QVBoxLayout()
        left.addWidget(self._build_shortcuts())
        left.addStretch(1)
        self._columns.addLayout(left, 11)
        right = QVBoxLayout()
        right.setSpacing(20)
        right.addWidget(self._build_texts("Marcar e desmarcar uma área", AREA_TEXTS))
        right.addWidget(self._build_first_steps())
        for title, texts in (("Linhas", THREADS_TEXTS), ("Backup", BACKUP_TEXTS)):
            right.addWidget(self._build_texts(title, texts))
        about = make_label(ABOUT, "muted")
        about.setWordWrap(True)
        right.addWidget(about)
        right.addStretch(1)
        self._columns.addLayout(right, 10)
        layout.addLayout(self._columns)
        layout.addStretch(1)
        page.addWidget(make_scroll(content))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Use one column in a small window.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        side = 20 if self.width() < NARROW_PAGE else 40
        self._layout.setContentsMargins(side, 32, side, 32)
        self._columns.setDirection(
            QBoxLayout.Direction.TopToBottom
            if self.width() < NARROW_PAGE
            else QBoxLayout.Direction.LeftToRight
        )

    def _build_shortcuts(self) -> QFrame:
        card, layout = make_card("Atalhos na tela de bordar")
        for what, key in SHORTCUTS:
            row = QHBoxLayout()
            row.setSpacing(16)
            label = make_label(what)
            label.setWordWrap(True)
            row.addWidget(label, 1)
            keys = make_label(key, "summary")
            keys.setWordWrap(True)
            keys.setAlignment(Qt.AlignmentFlag.AlignRight)
            row.addWidget(keys, 1)
            layout.addLayout(row)
        return card

    def _build_texts(self, title: str, texts: tuple[str, ...]) -> QFrame:
        card, layout = make_card(title)
        for text in texts:
            add_text(layout, text)
        return card

    def _build_first_steps(self) -> QFrame:
        card, layout = make_card("Primeiros passos")
        for number, text in enumerate(FIRST_STEPS, start=1):
            add_text(layout, f"{number}. {text}")
        self.welcome_button = make_button("Ver a explicação inicial")
        self.welcome_button.clicked.connect(self.welcome_requested)
        layout.addWidget(self.welcome_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return card
