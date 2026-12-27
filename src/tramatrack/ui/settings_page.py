"""The "Configurações" screen: reading, files, backup and version (RF49)."""

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from tramatrack import __version__
from tramatrack.application.settings import TextSize
from tramatrack.domain.fabric_setup import FabricSetup
from tramatrack.domain.threads import ANCHOR, DMC
from tramatrack.ui.brand_dialogs import EQUIVALENTS_QUESTION, EquivalentChooser
from tramatrack.ui.cards import add_text, make_card, make_scroll
from tramatrack.ui.fabric_chooser import FabricChooser
from tramatrack.ui.responsive import NARROW_PAGE, FlowLayout
from tramatrack.ui.toast import Toast
from tramatrack.ui.widgets import Switch, make_brand_button, make_button, make_label

TEXT_SIZES = (
    (TextSize.NORMAL, "Normal"),
    (TextSize.LARGE, "Grande"),
    (TextSize.LARGER, "Muito grande"),
)

FILES_TEXT = (
    "Os gráficos importados ficam só neste computador. "
    "Itens apagados ficam 30 dias na Lixeira."
)

BACKUP_TEXT = (
    "Guarde uma cópia dos seus projetos em um arquivo .zip, "
    "ou traga de volta um backup."
)

MAIN_TEXT = (
    "Vale para as sugestões de linhas dos próximos gráficos. Os projetos que já "
    "existem não mudam."
)

COPYRIGHT_WARNING = (
    "O backup inclui o arquivo original do gráfico. "
    "Guarde para você; não compartilhe gráficos de outras pessoas."
)


class SettingsPage(QWidget):
    """Cards of settings, two columns or one in a small window.

    The page only reports what the person asked for; a presenter calls the
    use cases.
    """

    export_requested = Signal()
    """Emitted when the person asks to export every project."""

    import_requested = Signal()
    """Emitted when the person asks to import a backup."""

    text_size_chosen = Signal(TextSize)
    """Emitted when the person picks a text size."""

    fabric_setup_chosen = Signal(object)
    """Emitted with the FabricSetup the person picks for new projects."""

    main_brand_chosen = Signal(str)
    """Emitted with the brand the person picks as the main catalog."""

    equivalent_brand_chosen = Signal(str)
    """Emitted with the brand of the equivalents, or an empty text for none."""

    swatch_symbols_chosen = Signal(bool)
    """Emitted when the person turns the symbols of the color samples on or off."""

    update_requested = Signal()
    """Emitted when the person asks to install the new version."""

    def __init__(self) -> None:
        """Build the page."""
        super().__init__()
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        self.equivalent_chooser = EquivalentChooser()
        self._folder: Path | None = None
        self.main_buttons: dict[str, QPushButton] = {}
        content = QWidget()
        layout = self._layout = QVBoxLayout(content)
        layout.setContentsMargins(40, 32, 40, 32)
        layout.setSpacing(22)
        self.heading = make_label("Configurações", "heading")
        layout.addWidget(self.heading)

        self.export_button = make_button("Exportar tudo")
        self.export_button.clicked.connect(self.export_requested)
        self.import_button = make_button("Importar backup")
        self.import_button.clicked.connect(self.import_requested)

        self._columns = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._columns.setSpacing(20)
        for cards in (
            (
                self._build_new_projects_card(),
                self._build_reading_card(),
                self._build_version_card(),
            ),
            (
                self._build_threads_card(),
                self._build_files_card(),
                self._build_backup_card(),
            ),
        ):
            column = QVBoxLayout()
            column.setSpacing(20)
            for card in cards:
                column.addWidget(card)
            column.addStretch(1)
            self._columns.addLayout(column, 1)
        layout.addLayout(self._columns)
        layout.addStretch(1)
        page.addWidget(make_scroll(content))
        self.toast = Toast(self)

    def show_data_folder(self, folder: Path) -> None:
        """Show where the projects are saved.

        Args:
            folder: The data folder.
        """
        self._folder = folder
        self.folder_label.setText(str(folder))
        self.open_folder_button.setEnabled(True)

    def show_text_size(self, size: TextSize) -> None:
        """Mark the current text size.

        Args:
            size: Size in use.
        """
        self.size_buttons[size].setChecked(True)

    def show_fabric_setup(self, setup: FabricSetup) -> None:
        """Mark the fabric and strands of new projects.

        Args:
            setup: Setup in use.
        """
        self.fabric_chooser.set_setup(setup)

    def show_brands(self, brands: Sequence[str], main: str, equivalent: str) -> None:
        """Show the brands to pick as the main catalog and the choices in use.

        Args:
            brands: Every brand, the main one included.
            main: The main brand.
            equivalent: Brand of the equivalents, or an empty text for none.
        """
        if list(brands) != list(self.main_buttons):
            for button in self.main_buttons.values():
                self._main_group.removeButton(button)
                self._main_flow.removeWidget(button)
                button.hide()
                button.deleteLater()
            self.main_buttons = {}
            for brand in brands:
                button = make_brand_button(brand)
                button.clicked.connect(
                    lambda _checked=False, brand=brand: self.main_brand_chosen.emit(
                        brand
                    )
                )
                self._main_group.addButton(button)
                self._main_flow.addWidget(button)
                self.main_buttons[brand] = button
        self.main_buttons[main].setChecked(True)
        self.equivalent_chooser.show_choice(equivalent, main)

    def show_swatch_symbols(self, show: bool) -> None:
        """Mark whether the color samples show symbols.

        Args:
            show: The choice in use.
        """
        self.symbols_switch.setChecked(show)

    def show_update(self, text: str, can_update: bool) -> None:
        """Tell whether there is a newer version.

        Args:
            text: What is known about it.
            can_update: Whether to offer "Atualizar".
        """
        self.update_label.setText(text)
        self.update_label.show()
        self.update_button.setVisible(can_update)

    def _fabric_changed(self) -> None:
        setup = self.fabric_chooser.setup()
        if setup is not None:
            self.fabric_setup_chosen.emit(setup)

    def _open_folder(self) -> None:
        if self._folder is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._folder)))

    def _build_new_projects_card(self) -> QFrame:
        card, layout = make_card("Novos projetos")
        self.fabric_chooser = FabricChooser("Tecido padrão", allow_other=False)
        self.fabric_chooser.changed.connect(self._fabric_changed)
        layout.addWidget(self.fabric_chooser)
        add_text(layout, "Dá para mudar em cada projeto na hora de importar.", "muted")
        return card

    def _build_threads_card(self) -> QFrame:
        card, layout = make_card("Linhas")
        layout.addWidget(make_label("Catálogo principal", "summary"))
        # The brands go to the next line when they do not fit.
        host = QWidget()
        self._main_flow = FlowLayout(host, spacing=8)
        self._main_group = QButtonGroup(self)
        layout.addWidget(host)
        add_text(layout, MAIN_TEXT, "muted")
        layout.addWidget(make_label(EQUIVALENTS_QUESTION, "summary"))
        self.equivalent_chooser.group.buttonClicked.connect(
            lambda: self.equivalent_brand_chosen.emit(self.equivalent_chooser.brand)
        )
        layout.addWidget(self.equivalent_chooser)
        self.show_brands((ANCHOR, DMC), ANCHOR, DMC)
        return card

    def _build_reading_card(self) -> QFrame:
        card, layout = make_card("Leitura")
        layout.addWidget(make_label("Tamanho do texto", "summary"))
        row = QHBoxLayout()
        row.setSpacing(8)
        group = QButtonGroup(self)
        self.size_buttons: dict[TextSize, QPushButton] = {}
        for size, text in TEXT_SIZES:
            button = make_button(text, "choice")
            button.setCheckable(True)
            button.clicked.connect(
                lambda _checked=False, size=size: self.text_size_chosen.emit(size)
            )
            group.addButton(button)
            self.size_buttons[size] = button
            row.addWidget(button)
        row.addStretch(1)
        layout.addLayout(row)
        self.size_buttons[TextSize.NORMAL].setChecked(True)
        self.symbols_switch = Switch("Símbolos nas amostras de “Conferir pontos”")
        self.symbols_switch.clicked.connect(self.swatch_symbols_chosen)
        layout.addWidget(self.symbols_switch)
        add_text(
            layout,
            "O tamanho dos quadradinhos do gráfico muda com o zoom, na tela de bordar.",
            "muted",
        )
        return card

    def _build_files_card(self) -> QFrame:
        card, layout = make_card("Arquivos")
        layout.addWidget(make_label("Onde seus projetos ficam", "summary"))
        self.folder_label = make_label("")
        self.folder_label.setWordWrap(True)
        self.folder_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        layout.addWidget(self.folder_label)
        self.open_folder_button = make_button("Abrir pasta")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.clicked.connect(self._open_folder)
        layout.addWidget(self.open_folder_button, alignment=Qt.AlignmentFlag.AlignLeft)
        add_text(layout, FILES_TEXT, "muted")
        return card

    def _build_backup_card(self) -> QFrame:
        card, layout = make_card("Backup")
        add_text(layout, BACKUP_TEXT)
        add_text(layout, COPYRIGHT_WARNING, "muted")
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addWidget(self.export_button)
        buttons.addWidget(self.import_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        return card

    def _build_version_card(self) -> QFrame:
        card, layout = make_card("Versão")
        self.version_label = make_label(f"TramaTrack {__version__}", "summary")
        layout.addWidget(self.version_label)
        self.update_label = make_label("")
        self.update_label.setWordWrap(True)
        self.update_label.hide()
        layout.addWidget(self.update_label)
        self.update_button = make_button("Atualizar")
        self.update_button.setAccessibleName("Atualizar o TramaTrack")
        self.update_button.clicked.connect(self.update_requested)
        self.update_button.hide()
        layout.addWidget(self.update_button, alignment=Qt.AlignmentFlag.AlignLeft)
        return card

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Keep the notice at the bottom.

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
        self.toast.reposition()
