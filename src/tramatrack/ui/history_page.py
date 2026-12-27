"""History page of one project, from the approved prototype (RF36, RF37)."""

from datetime import date, tzinfo

from PySide6.QtCore import Qt
from PySide6.QtGui import QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from tramatrack.domain.history import SessionHistory
from tramatrack.domain.progress import StitchCount
from tramatrack.ui.history_chart import (
    PLOT_HEIGHT,
    WIDTH,
    DailyPercentChart,
    HistoryChart,
    PercentChart,
    SessionChart,
    SessionValue,
    tenths_text,
)
from tramatrack.ui.responsive import NARROW_PAGE
from tramatrack.ui.session_popup import stitches_text, time_text
from tramatrack.ui.widgets import make_button, make_label

QWIDGETSIZE_MAX = 16_777_215
"""Qt's \"no maximum\" for a widget size."""

RECENT_SESSIONS = 4
"""How many sessions the "Sessões recentes" list shows."""


class HistoryPage(QWidget):
    """Progress of the project and what was done in each session."""

    def __init__(self) -> None:
        """Build the empty page."""
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        content = QWidget()
        self._body = QBoxLayout(QBoxLayout.Direction.LeftToRight, content)
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(0)
        self._body.addLayout(self._build_charts(), 1)
        # Takes what is left once the chart reaches its full width.
        self._body.addStretch(0)
        self._summary = self._build_summary()
        self._body.addWidget(self._summary)
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("historyScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll_area.setWidget(content)
        layout.addWidget(self.scroll_area, 1)
        self._hover_texts: list[str] = []
        self._share_texts: list[str] = []
        self._daily_texts: list[str] = []
        self._day_of_session: list[int] = []
        self._link_charts()
        self.show_history("", SessionHistory(), date.today())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        """Put the summary below the charts in a small window.

        Args:
            event: The resize event.
        """
        super().resizeEvent(event)
        narrow = self.width() < NARROW_PAGE
        self._body.setDirection(
            QBoxLayout.Direction.TopToBottom
            if narrow
            else QBoxLayout.Direction.LeftToRight
        )
        self._summary.setMinimumWidth(0 if narrow else 360)
        self._summary.setMaximumWidth(QWIDGETSIZE_MAX if narrow else 360)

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

    def _build_charts(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setContentsMargins(36, 28, 36, 0)
        column.setSpacing(10)
        self.chart = SessionChart()
        self.session_label = make_label("", "muted")
        column.addWidget(_title("Pontos por sessão", self.session_label))
        column.addWidget(self.chart)
        self.percent_section = QWidget()
        section = QVBoxLayout(self.percent_section)
        section.setContentsMargins(0, 0, 0, 0)
        section.setSpacing(10)
        self.percent_chart = PercentChart()
        self.percent_chart.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.percent_chart.setFixedHeight(PLOT_HEIGHT)
        self.share_label = make_label("", "muted")
        section.addWidget(_title("Porcentagem concluída por sessão", self.share_label))
        section.addWidget(self.percent_chart)
        column.addWidget(self.percent_section)
        self.daily_section = QWidget()
        section = QVBoxLayout(self.daily_section)
        section.setContentsMargins(0, 0, 0, 0)
        section.setSpacing(10)
        self.daily_chart = DailyPercentChart()
        self.daily_label = make_label("", "muted")
        section.addWidget(_title("Porcentagem concluída por dia", self.daily_label))
        section.addWidget(self.daily_chart)
        column.addWidget(self.daily_section)
        column.addStretch(1)
        return column

    def _link_charts(self) -> None:
        """Make the charts highlight the same session, or its day, together.

        The two charts of sessions also scroll together; the one of days has
        its own positions, so it scrolls on its own.
        """
        charts: tuple[HistoryChart, ...] = (self.chart, self.percent_chart)
        for chart in charts:
            chart.hovered.connect(self._show_session)
            for other in charts:
                if other is not chart:
                    chart.horizontalScrollBar().valueChanged.connect(
                        other.horizontalScrollBar().setValue
                    )
        self.daily_chart.hovered.connect(self._show_day)

    def _build_summary(self) -> QFrame:
        panel = QFrame()
        panel.setObjectName("sidePanel")
        panel.setAccessibleName("Resumo do projeto")
        panel.setMinimumWidth(360)
        panel.setMaximumWidth(360)
        column = QVBoxLayout(panel)
        column.setContentsMargins(28, 26, 28, 26)
        column.setSpacing(18)
        column.addWidget(self._build_progress())
        facts = QVBoxLayout()
        facts.setSpacing(0)
        facts.addWidget(_line())
        self.missing_row = QWidget()
        missing = QVBoxLayout(self.missing_row)
        missing.setContentsMargins(0, 0, 0, 0)
        missing.setSpacing(0)
        self.missing_label = make_label("", "fact")
        missing.addLayout(_fact("Faltam", self.missing_label))
        missing.addWidget(_line())
        facts.addWidget(self.missing_row)
        self.average_label = make_label("", "fact")
        self.time_label = make_label("", "fact")
        for name, value in (
            ("Média por sessão", self.average_label),
            ("Tempo bordando", self.time_label),
        ):
            facts.addLayout(_fact(name, value))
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

    def _build_progress(self) -> QWidget:
        """Block "Progresso": percent, bar and stitches done."""
        self.progress_block = QWidget()
        column = QVBoxLayout(self.progress_block)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(8)
        column.addWidget(make_label("PROGRESSO", "key"))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.percent_label = make_label("", "big")
        row.addWidget(self.percent_label, 0, Qt.AlignmentFlag.AlignBottom)
        done = make_label("concluído", "muted")
        done.setContentsMargins(0, 0, 0, 8)
        row.addWidget(done, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        column.addLayout(row)
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setRange(0, 100)
        column.addWidget(self.progress_bar)
        self.done_label = make_label("")
        column.addWidget(self.done_label)
        return self.progress_block

    def show_history(
        self,
        name: str,
        history: SessionHistory,
        today: date,
        zone: tzinfo | None = None,
        progress: StitchCount | None = None,
    ) -> None:
        """Show the history of a project.

        Args:
            name: Project name.
            history: Sessions of the project.
            today: The current date, to mark the sessions of today.
            zone: Time zone of the dates; the one of the computer by default.
            progress: Stitches done on the chart; None without a chart, which
                hides "Progresso", "Faltam" and the percent charts.
        """
        self._show_progress(progress)
        self.title_label.setText(f"{name} · Histórico")
        sessions = history.with_stitches
        days = [session.started_at.astimezone(zone).date() for session in sessions]
        bars = [
            SessionValue(f"{day:%d/%m}", session.stitch_count)
            for day, session in zip(days, sessions, strict=True)
        ]
        self._hover_texts = [
            f"{bar.day}: {stitches_text(bar.stitches)} em {time_text(session.counted)}"
            for bar, session in zip(bars, sessions, strict=True)
        ]
        self._set_percents(history, [bar.day for bar in bars], progress)
        by_day = [day for day, _ in history.stitches_by_day(zone)]
        self._day_of_session = [by_day.index(day) for day in days]
        self._set_daily(history, zone, progress)
        self.chart.set_values(bars)
        self.session_label.setText("")
        self.share_label.setText("")
        self.daily_label.setText("")
        if bars:
            self._show_session(len(bars) - 1)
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

    def _set_percents(
        self,
        history: SessionHistory,
        days: list[str],
        progress: StitchCount | None,
    ) -> None:
        self.percent_section.setVisible(progress is not None)
        if progress is None:
            self._share_texts = []
            self.percent_chart.set_values(())
            return
        percents = [
            StitchCount(done, progress.total).percent
            for done in history.done_after(progress.done)
        ]
        self._share_texts = [
            f"Até {day}: {percent}%"
            for day, percent in zip(days, percents, strict=True)
        ]
        self.percent_chart.set_values(
            [
                SessionValue(day, percent)
                for day, percent in zip(days, percents, strict=True)
            ]
        )

    def _set_daily(
        self,
        history: SessionHistory,
        zone: tzinfo | None,
        progress: StitchCount | None,
    ) -> None:
        self.daily_section.setVisible(progress is not None)
        values: list[SessionValue] = []
        self._daily_texts = []
        if progress is not None:
            for day, stitches in history.stitches_by_day(zone):
                # Rounded down, like the other percents of the project.
                tenths = stitches * 1000 // progress.total if progress.total else 0
                values.append(SessionValue(f"{day:%d/%m}", tenths))
                share = tenths_text(tenths) if tenths else "menos de 0,1%"
                self._daily_texts.append(
                    f"{day:%d/%m}: {share} ({stitches_text(stitches)})"
                )
        self.daily_chart.set_values(values)

    def _show_progress(self, progress: StitchCount | None) -> None:
        self.progress_block.setVisible(progress is not None)
        self.missing_row.setVisible(progress is not None)
        if progress is None:
            return
        self.percent_label.setText(f"{progress.percent}%")
        self.progress_bar.setValue(progress.percent)
        self.done_label.setText(f"{progress.done} de {stitches_text(progress.total)}")
        self.missing_label.setText(stitches_text(progress.missing))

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

    def _show_session(self, index: int) -> None:
        """Highlight a session, and its day, and describe them above the charts."""
        self.chart.highlight(index)
        self.session_label.setText(self._hover_texts[index])
        if self._share_texts:
            self.percent_chart.highlight(index)
            self.share_label.setText(self._share_texts[index])
        if self._daily_texts:
            self._highlight_day(self._day_of_session[index])

    def _show_day(self, index: int) -> None:
        """Highlight a day and the last of its sessions."""
        last = max(i for i, day in enumerate(self._day_of_session) if day == index)
        self._show_session(last)

    def _highlight_day(self, index: int) -> None:
        self.daily_chart.highlight(index)
        self.daily_label.setText(self._daily_texts[index])


def _title(heading: str, detail: QLabel) -> QWidget:
    """Heading of a chart with, on the right, the highlighted session."""
    title = QWidget()
    title.setMaximumWidth(WIDTH)
    row = QHBoxLayout(title)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(make_label(heading, "panel-heading"))
    row.addStretch(1)
    row.addWidget(detail)
    return title


def _fact(name: str, value: QLabel) -> QHBoxLayout:
    """One line of the summary: the name and, on the right, the value."""
    row = QHBoxLayout()
    row.setContentsMargins(0, 11, 0, 11)
    row.addWidget(make_label(name, "muted"))
    row.addStretch(1)
    row.addWidget(value)
    return row


def _line() -> QFrame:
    """Create the thin line between the facts of the summary."""
    line = QFrame()
    line.setObjectName("divider")
    line.setFixedHeight(1)
    return line
