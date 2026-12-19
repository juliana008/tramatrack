"""Screens of the approved prototype, still without functionality."""

from enum import StrEnum

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)


class Screen(StrEnum):
    """Every screen the main window can show."""

    PROJECTS = "projects"
    THREADS = "threads"
    TRASH = "trash"
    SETTINGS = "settings"
    HELP = "help"
    IMPORT = "import"
    PROJECT = "project"
    HISTORY = "history"


def make_label(text: str, role: str | None = None) -> QLabel:
    """Create a label, optionally tagged with a style sheet role.

    Args:
        text: Text shown by the label.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new label.
    """
    label = QLabel(text)
    if role is not None:
        label.setProperty("role", role)
    return label


def make_button(text: str, role: str | None = None) -> QPushButton:
    """Create a push button, optionally tagged with a style sheet role.

    Args:
        text: Text shown on the button.
        role: Value of the ``role`` property used by the style sheet.

    Returns:
        The new button.
    """
    button = QPushButton(text)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    if role is not None:
        button.setProperty("role", role)
    return button


class _Page(QWidget):
    """Base page with the prototype's margins and a heading."""

    def __init__(self, title: str) -> None:
        super().__init__()
        self.page_layout = QVBoxLayout(self)
        self.page_layout.setContentsMargins(40, 32, 40, 32)
        self.page_layout.setSpacing(28)
        self.heading = make_label(title, "heading")

    def finish(self) -> None:
        """Push the page content to the top."""
        self.page_layout.addStretch(1)


class ProjectsPage(_Page):
    """Project list; shows the first-run empty state while there is no data."""

    def __init__(self) -> None:
        """Build the empty state with the button to choose a file."""
        super().__init__("Projetos")
        self.page_layout.addWidget(self.heading)

        drop_area = QFrame()
        drop_area.setObjectName("dropArea")
        drop_layout = QVBoxLayout(drop_area)
        drop_layout.setContentsMargins(40, 48, 40, 48)
        drop_layout.setSpacing(12)
        drop_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for text, role in (
            ("Arraste o gráfico para cá", "heading"),
            ("PNG, JPG ou PDF, com uma ou várias páginas.", None),
            ("O arquivo fica só no seu computador.", "muted"),
            ("ou", "muted"),
        ):
            label = make_label(text, role)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            drop_layout.addWidget(label)
        self.choose_file_button = make_button("Escolher arquivo", "primary")
        drop_layout.addWidget(
            self.choose_file_button, alignment=Qt.AlignmentFlag.AlignCenter
        )
        self.page_layout.addWidget(drop_area, 1)


class ThreadsPage(_Page):
    """Thread stash ("Minhas linhas")."""

    def __init__(self) -> None:
        """Build the page with the link back to the project hidden."""
        super().__init__("Minhas linhas")
        self.back_button = make_button("Voltar para o projeto", "link")
        self.back_button.hide()
        self.page_layout.addWidget(
            self.back_button, alignment=Qt.AlignmentFlag.AlignLeft
        )
        self.page_layout.addWidget(self.heading)
        self.finish()

    def set_back_visible(self, visible: bool) -> None:
        """Show the link back to the project when opened from it.

        Args:
            visible: Whether the link back to the project is shown.
        """
        self.back_button.setVisible(visible)


class SimplePage(_Page):
    """Page that only shows its heading for now."""

    def __init__(self, title: str) -> None:
        """Build the page.

        Args:
            title: Heading of the page.
        """
        super().__init__(title)
        self.page_layout.addWidget(self.heading)
        self.finish()


class ImportWizard(QWidget):
    """Import assistant: Arquivo, Grid, Cores and Projeto steps."""

    STEPS = ("Arquivo", "Grid", "Cores", "Projeto")
    PAGE_TITLES = ("Confira o grid", "Confira as cores encontradas", "Últimos detalhes")

    closed = Signal()
    """Emitted when the person leaves the import."""

    finished = Signal()
    """Emitted when the person creates the project."""

    def __init__(self) -> None:
        """Build the wizard on its first page."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 24, 40, 24)
        layout.setSpacing(24)

        header = QHBoxLayout()
        header.addWidget(make_label("Importar gráfico", "heading"))
        header.addSpacing(32)
        self.step_labels: list[QLabel] = []
        for index, name in enumerate(self.STEPS, start=1):
            label = make_label(f"{index} {name}", "step")
            self.step_labels.append(label)
            header.addWidget(label)
            header.addSpacing(16)
        header.addStretch(1)
        self.cancel_button = make_button("Cancelar")
        header.addWidget(self.cancel_button)
        layout.addLayout(header)

        self.pages = QStackedWidget()
        for title in self.PAGE_TITLES:
            page = QWidget()
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            page_layout.addWidget(make_label(title, "heading"))
            page_layout.addStretch(1)
            self.pages.addWidget(page)
        layout.addWidget(self.pages, 1)

        footer = QHBoxLayout()
        self.back_button = make_button("Voltar")
        self.next_button = make_button("Continuar", "primary")
        footer.addWidget(self.back_button)
        footer.addStretch(1)
        footer.addWidget(self.next_button)
        layout.addLayout(footer)

        self.back_button.clicked.connect(self._go_back)
        self.next_button.clicked.connect(self._go_next)
        self.cancel_button.clicked.connect(self._cancel)
        self.restart()

    @property
    def step(self) -> int:
        """Index of the current page: 0 for Grid, 1 for Cores, 2 for Projeto."""
        return self.pages.currentIndex()

    def restart(self) -> None:
        """Go back to the first page, as when a new file is chosen."""
        self._show_step(0)

    def confirm_cancel(self) -> bool:
        """Ask whether to leave the import.

        Returns:
            True when the person chooses to leave.
        """
        box = QMessageBox(self)
        box.setWindowTitle("Importar gráfico")
        box.setText("Sair da importação?")
        box.setInformativeText(
            "O que você já conferiu neste gráfico será perdido. "
            "O arquivo original continua no seu computador."
        )
        stay = box.addButton("Continuar importando", QMessageBox.ButtonRole.RejectRole)
        leave = box.addButton("Sair", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(stay)
        box.exec()
        return box.clickedButton() is leave

    def _show_step(self, step: int) -> None:
        self.pages.setCurrentIndex(step)
        last = step == self.pages.count() - 1
        self.next_button.setText("Criar projeto" if last else "Continuar")
        for index, label in enumerate(self.step_labels):
            # The file step (index 0) is always done once the wizard is open.
            page_index = index - 1
            done = page_index < step
            name = self.STEPS[index]
            label.setText(f"✓ {name}" if done else f"{index + 1} {name}")
            label.setProperty("current", page_index == step)
            label.style().unpolish(label)
            label.style().polish(label)

    def _go_back(self) -> None:
        if self.step == 0:
            self.closed.emit()
        else:
            self._show_step(self.step - 1)

    def _go_next(self) -> None:
        if self.step == self.pages.count() - 1:
            self.finished.emit()
        else:
            self._show_step(self.step + 1)

    def _cancel(self) -> None:
        if self.confirm_cancel():
            self.closed.emit()


class ProjectPage(QWidget):
    """Stitching screen of one project."""

    def __init__(self) -> None:
        """Build the top bar of the project screen."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 16, 24, 16)
        layout.setSpacing(16)

        top_bar = QHBoxLayout()
        self.projects_button = make_button("Projetos", "link")
        top_bar.addWidget(self.projects_button)
        top_bar.addSpacing(24)
        top_bar.addWidget(make_label("Projeto", "heading"))
        top_bar.addStretch(1)
        self.history_button = make_button("Histórico")
        self.threads_button = make_button("Linhas")
        top_bar.addWidget(self.history_button)
        top_bar.addWidget(self.threads_button)
        layout.addLayout(top_bar)
        layout.addStretch(1)


class HistoryPage(_Page):
    """Session history and progress of one project."""

    def __init__(self) -> None:
        """Build the page with the link back to the chart."""
        super().__init__("Histórico")
        self.back_button = make_button("Voltar ao gráfico", "link")
        self.page_layout.addWidget(
            self.back_button, alignment=Qt.AlignmentFlag.AlignLeft
        )
        self.page_layout.addWidget(self.heading)
        self.finish()
