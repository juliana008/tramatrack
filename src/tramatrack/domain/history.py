"""Session history of a project: what each session did (RF36)."""

from dataclasses import dataclass
from datetime import date, timedelta, tzinfo

from tramatrack.domain.session import EmbroiderySession


@dataclass(frozen=True)
class SessionHistory:
    """The embroidery sessions of one project.

    A session in which more stitches were unmarked than marked counts as no
    stitches, as in the footer.

    Attributes:
        sessions: The sessions, oldest first, with the time not running.
    """

    sessions: tuple[EmbroiderySession, ...] = ()

    @property
    def time(self) -> timedelta:
        """Time embroidering in all sessions."""
        return sum((session.counted for session in self.sessions), timedelta())

    @property
    def with_stitches(self) -> tuple[EmbroiderySession, ...]:
        """The sessions with stitches done, oldest first."""
        return tuple(s for s in self.sessions if s.stitch_count > 0)

    def stitches_by_day(
        self, zone: tzinfo | None = None
    ) -> tuple[tuple[date, int], ...]:
        """Stitches done on each day that has sessions with stitches.

        A session belongs to the day it started.

        Args:
            zone: Time zone of the days; the one of the computer by default.

        Returns:
            Each day and its stitches, oldest first.
        """
        days: dict[date, int] = {}
        for session in self.with_stitches:
            day = session.started_at.astimezone(zone).date()
            days[day] = days.get(day, 0) + session.stitch_count
        return tuple(days.items())

    def done_after(self, done: int) -> tuple[int, ...]:
        """Stitches done on the chart when each session with stitches ended.

        Counted back from the stitches done now, so the last value is that
        number and stitches marked before the sessions were counted are
        where the first one starts. Stitches unmarked in a session without
        stitches done are taken from the next value.

        Args:
            done: Stitches done on the chart now.

        Returns:
            One value for each session of :attr:`with_stitches`, oldest first.
        """
        values: list[int] = []
        value = done
        for session in reversed(self.sessions):
            if session.stitch_count > 0:
                values.append(max(value, 0))
            # What happened after the last of them is already in ``done``.
            if values:
                value -= session.stitch_count
        return tuple(reversed(values))

    @property
    def average_stitches(self) -> int:
        """Stitches per session, among the sessions with stitches done."""
        done = [s.stitch_count for s in self.with_stitches]
        if not done:
            return 0
        # Halves round up, not to the even number as round() does.
        return (2 * sum(done) + len(done)) // (2 * len(done))
