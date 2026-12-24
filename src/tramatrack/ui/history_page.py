"""History page of one project, from the approved prototype (RF36)."""

from datetime import date, tzinfo

from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from tramatrack.domain.history import SessionHistory
from tramatrack.ui.history_chart import WIDTH, SessionBar, SessionChart
from tramatrack.ui.session_popup import stitches_text, time_text
from tramatrack.ui.widgets import make_button, make_label

RECENT_SESSIONS = 4
"""How many sessions the "Sessões recentes" list shows."""


class HistoryPage(QWidget):
    """Stitches of each session, their average and the time embroidering."""

    def __init__(self) -> None:
        """Build the empty page."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        body = QHBoxLayout()
        body.setSpacing(0)
        body.addLayout(self._build_chart(), 1)
        # Takes what is left once the chart reaches its full width.
        body.addStretch(0)
        body.addWidget(self._build_summary())
        layout.addLayout(body, 1)
        self._hover_texts: list[str] = []
        self.chart.hovered.connect(self._describe)
        self.show_history("", SessionHistory(), date.today())

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("projectHeader")
        header.setFixedHeight(60)
        row = QHBoxLayout(header)
        row.setContentsMargins(20, 0, 20, 0)
        row.setSpacing(16)
        self.back_button = make_button("‹ Voltar ao gráfico", "back")
        row.addWidget(self.back_button)
        self.title_label = make_label("", "project-name")
        row.addWidget(self.title_label)
        row.addStretch(1)
        return header

    def _build_chart(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setContentsMargins(36, 28, 36, 28)
        column.setSpacing(10)
        title = QWidget()
        title.setMaximumWidth(WIDTH)
        row = QHBoxLayout(title)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(make_label("Pontos por sessão", "panel-heading"))
        row.addStretch(1)
        self.session_label = make_label("", "muted")
        row.addWidget(self.session_label)
        column.addWidget(title)
        self.chart = SessionChart()
        column.addWidget(self.chart)
        column.addStretch(1)
        return column

    def _build_summary(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setAccessibleName("Resumo do projeto")
        panel.setFixedWidth(360)
        column = QVBoxLayout(panel)
        column.setContentsMargins(28, 26, 28, 26)
        column.setSpacing(18)
        facts = QVBoxLayout()
        facts.setSpacing(0)
        facts.addWidget(_line())
        self.average_label = make_label("", "fact")
        self.time_label = make_label("", "fact")
        for name, value in (
            ("Média por sessão", self.average_label),
            ("Tempo bordando", self.time_label),
        ):
            row = QHBoxLayout()
            row.setContentsMargins(0, 11, 0, 11)
            row.addWidget(make_label(name, "muted"))
            row.addStretch(1)
            row.addWidget(value)
            facts.addLayout(row)
            facts.addWidget(_line())
        column.addLayout(facts)
        recent = QVBoxLayout()
        recent.setSpacing(12)
        recent.addWidget(make_label("SESSÕES RECENTES", "key"))
        self._recent_layout = QVBoxLayout()
        self._recent_layout.setSpacing(12)
        recent.addLayout(self._recent_layout)
        column.addLayout(recent)
        column.addStretch(1)
        self.recent_rows: list[tuple[str, str, str]] = []
        """Date, time and stitches written on each recent session, in order."""
        self._recent_widgets: list[QWidget] = []
        return panel

    def show_history(
        self,
        name: str,
        history: SessionHistory,
        today: date,
        zone: tzinfo | None = None,
    ) -> None:
        """Show the history of a project.

        Args:
            name: Project name.
            history: Sessions of the project.
            today: The current date, to mark the sessions of today.
            zone: Time zone of the dates; the one of the computer by default.
        """
        self.title_label.setText(f"{name} · Histórico")
        sessions = history.with_stitches
        days = [session.started_at.astimezone(zone).date() for session in sessions]
        bars = [
            SessionBar(f"{day:%d/%m}", session.stitch_count)
            for day, session in zip(days, sessions, strict=True)
        ]
        self._hover_texts = [
            f"{bar.day}: {stitches_text(bar.stitches)} em {time_text(session.counted)}"
            for bar, session in zip(bars, sessions, strict=True)
        ]
        self.session_label.setText("")
        self.chart.set_bars(bars)
        self.average_label.setText(stitches_text(history.average_stitches))
        self.time_label.setText(time_text(history.time))
        self._show_recent(
            [
                (
                    bar.day + (" (hoje)" if day == today else ""),
                    time_text(session.counted),
                    stitches_text(bar.stitches),
                )
                for day, bar, session in zip(days, bars, sessions, strict=True)
            ][-RECENT_SESSIONS:][::-1]
        )

    def _show_recent(self, rows: list[tuple[str, str, str]]) -> None:
        for widget in self._recent_widgets:
            widget.hide()
            widget.deleteLater()
        self._recent_widgets = []
        self.recent_rows = rows
        for day, time, stitches in rows:
            widget = QWidget()
            row = QHBoxLayout(widget)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            row.addWidget(make_label(day))
            row.addWidget(make_label(f"· {time}", "muted"))
            row.addStretch(1)
            row.addWidget(make_label(stitches))
            self._recent_layout.addWidget(widget)
            self._recent_widgets.append(widget)

    def _describe(self, index: int) -> None:
        self.session_label.setText(self._hover_texts[index])


def _line() -> QFrame:
    """Create the thin line between the facts of the summary."""
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line
